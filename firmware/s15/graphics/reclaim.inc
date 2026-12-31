/* SPDX-License-Identifier: GPL-2.0-or-later
 * Used by the lab and playback tasks before their large allocations.
 * Both can skip reclamation if menu state is changing. All shelf and
 * preview bitmap reads are under menu_sem. Never do I/O under it. */
static unsigned studio_art_attempted;
void studio_trim_graphics(void)
{
    extern void studio_detach_themes(uint8_t **out);
    if (!menu_sem || menu_shown || studio_menu_opening || studio_menu_returning ||
        studio_art_loading || ml_shutdown_requested || take_semaphore(menu_sem,1)) return;
    uint8_t *out[4]={0};
    if (!menu_shown && !studio_menu_opening && !studio_menu_returning &&
        !studio_art_loading && !studio_popup_active())
    {
        out[0]=roll_data;
        roll_data=NULL;
        studio_detach_themes(out);
    }
    give_semaphore(menu_sem);
    for (int i=0;i<4;i++) if (out[i]) free(out[i]);
}

/* Run from menu_redraw_task only. Prefer a plain list or the classic
 * panel over repeatedly attempting a load on a missing or damaged card. */
static void studio_menu_art(void)
{
    if ((!edit_mode && roll_data) || studio_popup_active() || !menu_shown || ml_shutdown_requested) return;
    struct menu *top=get_selected_toplevel_menu();
    if (!top) return;
    int shelf=studio_style && top->icon==ST_FILM && !roll_data && studio_rolls;
    struct menu_entry *entry=edit_mode ? get_selected_menu_entry(top) : NULL;
    int theme=entry && entry->priv==&studio_dash_theme;
    if (!shelf && !theme) return;

    unsigned bit=shelf ? 1u : 2u;
    if ((studio_art_attempted & bit) || take_semaphore(menu_sem,1)) return;
    studio_art_attempted|=bit;
    studio_art_loading=1;
    give_semaphore(menu_sem);
    if (shelf) studio_load_rolls();
    else
    {
        extern void studio_load_dials(void);
        studio_load_dials();
    }
    studio_art_loading=0;
}
