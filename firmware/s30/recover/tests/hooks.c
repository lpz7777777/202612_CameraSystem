/* SPDX-License-Identifier: GPL-2.0-or-later */
unsigned total_bytes(void){return sl_total;}
unsigned state_value(void){return sl_state;}
unsigned finished(void){return sl_complete;}
unsigned file_moves(void){return moves;}
unsigned io_reason(void){return sl_fault;}
void missing_card(int yes){card.drive_letter=yes?"X":"B";}
void fail_io(int code){block_io=code;}
void begin_set(int physical){
    assert(!pending && !held && !allocations);
    sl_set_key=physical?get_current_task_id():0;
    sl_update_menu[0].select(NULL,1);
    sl_set_key=0;
    assert(!!pending==!!held);
}
int queued_action(void){return pending?(parameter?1:0):-1;}
void finish_set(void){
    assert(pending && held);
    int prior=redraws;
    pending(parameter);
    pending=NULL;
    assert(!held && !allocations && redraws==prior+1);
}
const char *label(void){
    static char text[64];
    sl_update_menu[0].update(NULL,text);
    return text;
}
void advance(unsigned n){ms+=n;}
void failures(int create,int alloc,int rename_no){
    fail_create=create;
    fail_alloc=alloc;
    moves=0;
    fault=rename_no;
}
