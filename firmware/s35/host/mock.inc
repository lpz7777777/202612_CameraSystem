static unsigned mock_addr,mock_dec,mock_mutate,mock_reads;
static unsigned mock_pixel(unsigned a){
    mock_reads++;
    return mock_mutate ? a+mock_reads : a;
}
#include <stdint.h>
static unsigned tick_us,timer_rc,start_flag=2,trigger[32],d5_calls;
static unsigned GetD5Mock(void){tick_us+=3;return tick_us;}
#define MEM(a) start_flag
#define GET_DIGIC_TIMER() GetD5Mock()
static unsigned edmac_get_state(unsigned r){return trigger[r];}
static unsigned mock_d5_mode,mock_d5_spam;
static unsigned shamem_read(unsigned r){
    if(mock_addr) switch (r) {
        case 0xc0f26908:case 0xc0f26c08:case 0xc0f26208:return mock_addr;
        case 0xc0f0502c:return mock_dec?7:10;
        case 0xc0f05034:case 0xc0f05038:return 7;
        case 0xc0f05204:return 3;
        case 0xc0f05214:return 5;
    }
    if(mock_d5_mode) switch(r) {
        case 0xc0f0502c:return 10;
        case 0xc0f05034:return mock_d5_mode==1?0:7;
        case 0xc0f05038:return 7;
        case 0xc0f05204:case 0xc0f05210:return 3;
        case 0xc0f05214:return 5;
        case 0xc0f26c0c:return 0x00d70008;
        case 0xc0f26c10:case 0xc0f26c14:return 0x70480;
        case 0xc0f26610:return 1024+mock_d5_spam;
    }
    return r&65535;
}
static int mock_timer(unsigned delay,void *arg){d5_calls++;return timer_rc;}
#define SetHPTimerAfterNow(delay,irq,over,arg) mock_timer(delay,arg)
