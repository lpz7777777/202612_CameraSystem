/* SPDX-License-Identifier: GPL-2.0-or-later
 * Personal layouts. Only invoke a film writer on a physical confirmed SET.
 * A late/failed property acknowledgement must not switch the dashboard. */
CONFIG_INT("studio.minimal",studio_minimal,0);
CONFIG_INT("studio.q.order",studio_q_order,0);
static CONFIG_INT("studio.quick.order",quick_order,0);
static CONFIG_INT("studio.scene.a",scene_a,6|(1<<4)|(1<<6)|(1<<7)|(1<<9)|(1<<10)|(1<<11));
static CONFIG_INT("studio.scene.b",scene_b,2|(2<<4)|(1<<7)|(1<<9)|(1<<10)|(1<<11));
static CONFIG_INT("studio.scene.c",scene_c,9|(3<<4)|(1<<7)|(1<<9)|(1<<10)|(1<<11));
static int *const banks[]={&scene_a,&scene_b,&scene_c};
static int bank,star_stock=1,grid_position,quick_position;
static unsigned scene_pending,save_at;
static const char *scene_note;
static int save_bank=-1;
static const char *const q_names[]={"ISO","White Balance","AF mode","Image quality",
                                    "Drive mode","Exposure comp.","Picture Style"};
#include "layout.h"

static void scene_finish(int confirmed)
{
    unsigned v=scene_pending;
    if (!v) return;
    scene_pending=0;
    scene_note=confirmed?"Applied":"Not confirmed";
    if (!confirmed) return;
    studio_dash_theme=(v>>4)&3;
    studio_minimal=(v>>6)&1;
    studio_lv_color=(v>>7)&3;
    studio_lv_ui=(v>>9)&1;
    studio_rolls=(v>>10)&1;
    studio_lv_hold=(v>>11)&3;
    studio_q_order=v>>13;
    config_dirty=1;
}
static MENU_SELECT_FUNC(scene_command)
{
    if (!gui_menu_shown() || studio_film_busy || (unsigned)bank>=3 || delta!=1 ||
        !entry_being_updated || entry_being_updated->select!=scene_command) return;
    unsigned now=get_ms_clock();
    int save=priv!=NULL;
    int again=save_bank==bank && now-save_at<3000u;
    save_bank=-1;
    if (save)
    {
        unsigned id=studio_film_current_id();
        if (!id) {scene_note="Load film first";return;}
        if (!again) {save_at=now;save_bank=bank;scene_note="SET again to save";return;}
        *banks[bank]=id | ((studio_dash_theme&3)<<4) | (!!studio_minimal<<6) |
            ((studio_lv_color&3)<<7) | (!!studio_lv_ui<<9) | (!!studio_rolls<<10) |
            ((studio_lv_hold&3)<<11) | ((studio_q_order&0x3ffff)<<13);
        scene_note="Saved";config_dirty=1;return;
    }
    unsigned v=*banks[bank],id=v&15;
    if (!id || id>10 || ((v>>7)&3)>2 || (v>>31) || studio_film_blocked())
    {scene_note="Unavailable";return;}
    scene_pending=v;
    scene_note="Checking";
    studio_load_stock(id);
    if (!studio_film_busy && scene_pending) scene_finish(0);
}
static MENU_UPDATE_FUNC(scene_description)
{
    if ((unsigned)bank>=3) return;
    unsigned v=*banks[bank],id=v&15;
    if (entry->priv) {
        if (save_bank>=0 && (!entry->selected || save_bank!=bank || (unsigned)get_ms_clock()-save_at>=3000))
        {save_bank=-1;scene_note=NULL;}
        MENU_SET_VALUE("%s",scene_note?rbf_translate(scene_note):"--");
    } else if (id && id<=10)
        MENU_SET_VALUE("%s  %s",rbf_translate(studio_film_stock[id].name),
                         ((const char*[]){"-","A","C","E"})[(v>>4)&3]);
}
static MENU_SELECT_FUNC(star_choose)
{
    star_stock=(star_stock-1+delta+10)%10+1;
}
static MENU_SELECT_FUNC(favorite_toggle)
{
    if (delta==1 && star_stock>=1 && star_stock<=10 && entry_being_updated &&
        entry_being_updated->select==favorite_toggle)
    {studio_stars^=1<<star_stock;config_dirty=1;}
}
static MENU_UPDATE_FUNC(star_info)
{
    if (entry->select==star_choose) MENU_SET_VALUE("%s",rbf_translate(studio_film_stock[star_stock].name));
    else MENU_SET_VALUE("%s",rbf_translate((studio_stars&(1<<star_stock))?"Starred":"Add star"));
}
static MENU_SELECT_FUNC(pick_layout)
{
    int quick=(int)(uintptr_t)priv;
    int *order=quick?&quick_order:&studio_q_order;
    *order=s24_swap(*order,quick,quick?quick_position:grid_position,delta);
    config_dirty=1;
}
static const char *quick_name(unsigned id);
static MENU_UPDATE_FUNC(layout_info)
{
    int quick=(int)(uintptr_t)entry->priv;
    unsigned id=s24_slot(quick?quick_order:studio_q_order,quick,quick?quick_position:grid_position);
    MENU_SET_VALUE("%s",rbf_translate(quick?quick_name(id):q_names[id]));
}
#define ST_STEP(title,fn,info,n,tip) { .name=title, .select=fn, .update=info, .priv=(void*)(n),.icon_type=IT_ACTION,.help=tip }
static struct menu_entry scene_rows[]={
    {.name="Profile",.priv=&bank,.max=2,.choices=(const char*[]){"C1","C2","C3"}},
    ST_STEP("Load profile",scene_command,scene_description,0,"SET loads the film, dashboard, Q grid and finder."),
    ST_STEP("Save profile",scene_command,scene_description,1,"Press SET twice to store this setup. Exposure stays unchanged."),
    ST_STEP("Choose favorite",star_choose,star_info,0,"Turn the dial. This does not load the film."),
    ST_STEP("Favorite",favorite_toggle,star_info,1,"SET toggles a star. Find Stars and Recent on the shelf."),
    MENU_EOL
};
static struct menu_entry layout_rows[]={
    {.name="Minimal display",.priv=&studio_minimal,.max=1,.icon_type=IT_BOOL},
    {.name="Q position",.priv=&grid_position,.max=5,.choices=(const char*[]){"1","2","3","4","5","6"}},
    ST_STEP("Q control",pick_layout,layout_info,0,"Turn to assign. Existing controls swap places."),
    {.name="Quick position",.priv=&quick_position,.max=7,.choices=(const char*[]){"1","2","3","4","5","6","7","8"}},
    ST_STEP("Quick control",pick_layout,layout_info,1,"Turn to swap. Reopen the main menu to see the layout."),
    ST_LV_PREFS
    ST_LINK(8,"Finder tools","Open Overlay for guides, focus and histogram."),
    MENU_EOL
};
#undef ST_STEP
