/* GPL-2.0-or-later. A binding selects an existing Canon style. Never
 * write PS data or change a user's three profile definitions. */
static CONFIG_INT("studio.film.slots", studio_slots, 0);
static int studio_slot(int id)
{
    if (id < 1 || id >= COUNT(studio_film_stock)) return 0;
    return (studio_slots >> (2*(id-1))) & 3;
}

static struct studio_film_settings studio_film_target(int id)
{
    struct studio_film_settings value = studio_film_stock[id].settings;
    int slot = studio_slot(id);
    if (slot) value.style = 7 + slot;
    return value;
}

static int studio_slot_next(int id)
{
    if (id < 1 || id >= COUNT(studio_film_stock)) return 0;
    unsigned shift = 2*(id-1);
    int next = (studio_slot(id)+1)&3;
    studio_slots = (studio_slots & ~(3u << shift)) | (next << shift);
    config_dirty = 1;
    menu_redraw();
    return 1;
}
