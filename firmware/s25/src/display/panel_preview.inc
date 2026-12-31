/* Use the real values even in the selector. Rendering the preview must
 * not adopt the front buffer, trigger another redraw or update 'last'. */
int studio_panel_preview(void)
{
    if (!panel_data || !DISPLAY_IS_ON || !gui_menu_shown() ||
        studio_film_powering_off() || sensor_cleaning || lens_info.job_state)
        return 0;
    struct dash_data d = panel_read();
    if (d.theme)
    {
        panel_render(&d,15,1);
        /* The menu uses a different palette past index 79. Substitute
         * stable colors in the preview only. No palette state is changed. */
        if (d.theme==PANEL_ROLL || d.theme==PANEL_RIDGE)
        {
            int roll=d.theme==PANEL_ROLL;
            int width=roll?224:720, height=roll?240:120;
            uint8_t *p=bmp_vram()+(roll?61:206)*BMPPITCH+(roll?23:0);
            for (int y=0; y<height; ++y,p+=BMPPITCH)
                for (int x=0; x<width; ++x)
                    if (p[x]>=104) p[x]=p[x]==104?4:p[x]==105?COLOR_ORANGE:COLOR_YELLOW;
        }
    }
    else dash_render(&d);
    return 1;
}
