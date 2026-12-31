/* SPDX-License-Identifier: GPL-2.0-or-later
 * Studio output paths are exclusive to the capture watcher (PND) or the
 * one developer (all image writes and JOK). Never use ML's create-and-
 * remove convenience API here. DryOS offers no proven atomic no-replace
 * on this camera. Stop if a read-only probe succeeds or parent disappears. */
extern FILE *studio_create_file(const char *);
static int lab_vacant(const char *path)
{
    if (lab_stopping() || get_ml_card()!=get_shooting_card() || lab_exists(path)) return 0;
    char parent[64];
    unsigned n=strlen(path);
    if (!n || n>=sizeof(parent)) return 0;
    while (n && path[n-1]!='/') n--;
    if (n<2 || !path[n]) return 0;
    memcpy(parent,path,n-1);parent[n-1]=0;
    if (!is_dir(parent))
    {
        if (n!=24 || memcmp(parent,"ML/FILM/BACKUP/",15) || !is_dir("ML/FILM/BACKUP")) return 0;
    }
    if (lab_stopping()) return 0;
    FILE *old=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    if (old) { FIO_CloseFile(old);return 0; }
    uint32_t size=0;
    return !lab_stopping() && get_ml_card()==get_shooting_card() &&
           FIO_GetFileSize(path,&size)!=0;
}
static FILE *lab_create_new(const char *path)
{
    return lab_vacant(path)?studio_create_file(path):NULL;
}
