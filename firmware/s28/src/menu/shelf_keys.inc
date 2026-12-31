/* SPDX-License-Identifier: GPL-2.0-or-later
 * Included by menu.c before studio_ui.inc. Selection is independent of the
 * active recipe. Only the existing SET handler may apply or restore one. */
static int shelf_category;

static void shelf_reset(void)
{
    shelf_category = 0;
}

/* IDs are the persistent studio_film_stock indices. Call with the menu
 * semaphore held and room for eleven IDs. The restore action is last,
 * visible only in All and only if it is visible in ML's original menu. */
static int shelf_items(struct menu *m, int *ids, int category)
{
    /* 0 All, 1 color negative, 2 slide, 3 monochrome, 4 cinema. */
    static const uint8_t group[] = {0, 1, 1, 1, 1, 2, 1, 1, 2, 4, 3};
    if (!m || m->icon != ST_FILM || !ids) return 0;
    unsigned visible = 0;
    for (struct menu_entry *e = m->children; e; e = e->next)
    {
        if (e->select != studio_film_select || !is_visible(e)) continue;
        unsigned id = (uintptr_t)e->priv;
        if (id < COUNT(group)) visible |= 1u << id;
    }
    int n = 0;
    if (category==6)
    {
        for (unsigned i=0;i<7;i++)
        {
            unsigned id=((unsigned)studio_recent>>(4*i))&15;
            if (id && id<COUNT(group) && (visible&(1u<<id)))
            { ids[n++]=id; visible&=~(1u<<id); }
        }
        return n;
    }
    for (unsigned id = 1; id < COUNT(group); ++id)
        if ((visible & (1u << id)) && (!category || group[id] == category || (category==5 && (studio_stars&(1u<<id)))))
            ids[n++] = id;
    if (!category && (visible & 1)) ids[n++] = 0;
    return n;
}

static void shelf_move(struct menu *m, int direction, int change_category)
{
    int ids[11], n = 0, category = shelf_category;
    take_semaphore(menu_sem, 0);
    /* An entire category can be hidden by Customize Menus. */
    for (int i = 0; i < 7; ++i)
    {
        if (change_category) category = (category + direction + 7) % 7;
        n = shelf_items(m, ids, category);
        if (n || !change_category) break;
    }
    if (!n)
    {
        category = 0;
        n = shelf_items(m, ids, category);
    }
    if (n && m->selected)
    {
        struct menu_entry *old = get_selected_menu_entry(m);
        int index = 0;
        if (!change_category && old)
        {
            for (int i = 0; i < n; ++i)
                if (ids[i] == (int)(uintptr_t)old->priv)
                    index = (i + direction%n + n) % n;
        }
        for (struct menu_entry *e = m->children; e; e = e->next)
            e->selected = e->select == studio_film_select &&
                          (int)(uintptr_t)e->priv == ids[index] && is_visible(e);
        shelf_category = category;
        caret_position = 0;
    }
    give_semaphore(menu_sem);
}

/* Keep ML in charge of all left/right navigation, including auto-repeat.
 * Only wheel events move across the shelf. Browsing never invokes SET. */
static int shelf_handle_key(struct menu *m, int key, int loaded, int steps)
{
    if (!m || m->icon != ST_FILM || !studio_style || junkie_mode ||
        customize_mode || SUBMENU_OR_EDIT || menu_lv_transparent_mode || menu_help_active)
        return 0;

    int gallery = studio_rolls && loaded;
    int vertical = gallery && (key == BGMT_PRESS_UP || key == BGMT_PRESS_DOWN);
    int next = key == BGMT_WHEEL_RIGHT || key == BGMT_WHEEL_DOWN;
    int prev = key == BGMT_WHEEL_LEFT || key == BGMT_WHEEL_UP;
    if (!(vertical || next || prev || (gallery && key == BGMT_MENU))) return 0;

    struct menu_entry *entry = get_selected_menu_entry(m);
    if (!entry || entry->select != studio_film_select || !is_visible(entry)) return 0;
    if (key == BGMT_MENU)
    {
        shelf_reset();
        select_menu_by_name("Quick", "");
        return 1;
    }
    if (!gallery) shelf_reset();
    shelf_move(m, (next || key == BGMT_PRESS_DOWN) ? steps : -steps, vertical);
    return 1;
}
