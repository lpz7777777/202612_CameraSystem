/* EOS 700D / Magic Lantern. GPL-2.0. Included in menu.c. */
static MENU_UPDATE_FUNC(language_update)
{
    if (!rbf_language_available())
    {
        MENU_SET_VALUE("English");
        MENU_SET_WARNING(MENU_WARN_NOT_WORKING, "Check ML/data/zh_cn.bin and restart.");
    }
}

static struct menu_entry language_menu[] = {
    {
        .name = "Language",
        .priv = &ml_language,
        .max = 1,
        .choices = (const char *[]) {"English", "Chinese"},
        .icon_type = IT_DICE,
        .update = language_update,
        .help = "SET: Switch menu language.",
    }
};
