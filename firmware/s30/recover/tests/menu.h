/* SPDX-License-Identifier: GPL-2.0-or-later
 * Inject before the real updater. Host hooks never invoke a physical device.
 * task_create deliberately defers execution so Python can check whether the
 * first SET altered counters before the verification worker ran. */
#define MEM_LAB_PIN 16
#define MEM_DMA 1
#define MENU_SELECT_FUNC(f) void f(void *priv, int delta)
#define MENU_UPDATE_FUNC(f) void f(void *entry,char *info)
#define MENU_SET_VALUE(...) snprintf(info,64,__VA_ARGS__)
#define IT_ACTION 3
struct menu_entry {
    const char *name;
    void (*select)(void *,int);
    void (*update)(void *,char *);
    int icon_type;
    const char *help;
};
static int sl_set_key,held,disabled,allocations,redraws,fail_create,fail_alloc;
static void (*pending)(void *);
static void *parameter;
static int get_current_task_id(void){return 81;}
static int sl_claim(void){if(held)return 0;held=1;return 1;}
static void sl_release(void){assert(held);held=0;}
static void sl_disable(void){disabled++;}
static void menu_redraw(void){redraws++;}
static void *__mem_malloc(unsigned n,unsigned mode,const char *file,int line){
    assert(mode==(MEM_DMA|MEM_LAB_PIN) && !allocations && held);
    if(fail_alloc)return NULL;
    allocations++;
    return malloc(n);
}
static void __mem_free(void *p){assert(p && allocations==1);free(p);allocations--;}
static unsigned task_create(const char *name,int priority,unsigned size,
                            void (*fn)(void *),void *arg){
    assert(!strcmp(name,"LinkUpdate") && fn && held && !pending);
    if(fail_create)return 0;
    pending=fn;
    parameter=arg;
    return 2;
}
