#include <stdint.h>
static unsigned tick_us,timer_rc,start_flag=2,trigger[32],d5_calls;
static unsigned GetD5Mock(void){tick_us+=3;return tick_us;}
#define MEM(a) start_flag
#define GET_DIGIC_TIMER() GetD5Mock()
static unsigned edmac_get_state(unsigned r){return trigger[r];}
static unsigned shamem_read(unsigned r){return r&65535;}
static int mock_timer(unsigned delay,void *arg){d5_calls++;return timer_rc;}
#define SetHPTimerAfterNow(delay,irq,over,arg) mock_timer(delay,arg)
