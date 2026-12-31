/* SPDX-License-Identifier: GPL-2.0-or-later
 * Appended to S21's memory-file test by test_io.py. */
int main(int argc,char **argv)
{
    CHECK(argc==5);
    original=load(argv[1]);
    graded=load(argv[2]);
    struct memfile expected=load(argv[3]);
    unsigned skip=2;
    while (graded.data[skip]==255 && (graded.data[skip+1]&240)==224)
        skip+=2+256*graded.data[skip+2]+graded.data[skip+3];
    vlen=graded.len-skip+2;
    old_pos=cr_lay_u32(original.data+98);
    old_rgb=cr_lay_u32(original.data+71682);
    new_rgb=(old_pos+vlen+3u)&~3u;
    new_raw=new_rgb+1746360u;
    total=new_rgb+original.len-old_rgb;
    CHECK(expected.len==total);
    candidate=malloc(original.len+graded.len+4); CHECK(candidate);
    replacement=malloc(original.len); CHECK(replacement && graded.len<original.len);
    hash=lab_sum(2166136261u,graded.data,graded.len);
    raw_hash=lab_sum(2166136261u,original.data,original.len);
    for (unsigned cap=8192;cap<=65536;cap*=2) {
        scenario=BASE;
        one(SUCCESS,cap,CR_SAVED,"SUCCESS");
        CHECK(!memcmp(candidate,expected.data,total));
        CHECK(obs.largest==cap && obs.write_bytes==total && obs.verify_bytes==total);
        CHECK(obs.verify_input>=old_pos+graded.len+original.len-old_rgb);
#ifdef OPT
        CHECK(lab_diag.cr_chunk==cap && lab_diag.cr_pairs);
        CHECK(lab_diag.cr_src_us && lab_diag.cr_dest_us && lab_diag.cr_check_us);
#endif
#if defined(ALIGN_BUILD)
        CHECK(lab_diag.cr_align==ALIGN_BUILD);
        /* One 4 KiB identity check per pass is outside cr_read_page. */
        CHECK(lab_diag.cr_build_src_us==10*(obs.reads-1));
        CHECK(lab_diag.cr_src_us-lab_diag.cr_build_src_us==10*(obs.verify_count-1));
        CHECK(!!lab_diag.cr_shift_bytes==ALIGN_BUILD);
#endif
        printf("TRACE %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u\n",cap,obs.switches,
            obs.unaligned,obs.unaligned_write,obs.reads,obs.writes,obs.verify_reads,
            obs.write_bytes,obs.verify_bytes,obs.verify_input,lab_diag.cr_pairs,
            obs.build_skew,obs.skew_bytes,obs.read_bytes,lab_diag.cr_shift_bytes,obs.check_switch);
        if (atoi(argv[4])) {
#ifdef BATCH
            CHECK(lab_diag.cr_batch==8 && peak_extra==6 && dropped==6);
            unsigned fast_switches=obs.switches;
            for (unsigned depth=2;depth<=7;depth++) {
                requested=depth;
                one(SUCCESS,cap,CR_SAVED,"DEPTH");
                CHECK(lab_diag.cr_batch==depth && !memcmp(candidate,expected.data,total));
            }
            requested=8;
            for (scenario=DEEP_SHORT;scenario<GROUP_END;scenario++) {
                int success=scenario==DEEP_REOPEN || scenario==DEEP_WRITE ||
                    scenario==V_REOPEN || scenario==V_TOUCH || scenario>=SLOW;
                int failure=scenario==DEEP_SHORT ? CR_IO :
                    (scenario==DEEP_STOP || scenario==V_STOP) ? -1 : CR_VERIFY;
                if (scenario==FAIL_SECOND && cap==8192) {
                    one(SUCCESS,cap,CR_MEMORY,"REJECT");
                    CHECK(!renames && !files[active].data);
                    continue;
                }
                one(SUCCESS,cap,success?CR_SAVED:failure,"BATCH");
                CHECK(dropped==peak_extra);
                if (scenario==SLOW || scenario==VERY_SLOW)
                    CHECK(inject==1 && obs.switches>fast_switches*2);
                if (scenario==SLOW_SPIKE) CHECK(inject==1 && obs.switches==fast_switches);
                if (scenario==FRAGMENT) CHECK(alloc_calls==8 && lab_diag.cr_batch==8);
                if (scenario==LOW_FREE) CHECK(alloc_calls==1 && lab_diag.cr_batch==2);
                if (scenario==NO_EXTRA) CHECK(alloc_calls==2 && lab_diag.cr_batch==2);
                if (scenario==DEEP_REOPEN || scenario==DEEP_WRITE ||
                    scenario==V_REOPEN || scenario==V_TOUCH) CHECK(resumed==1);
                if (scenario<SPLIT) CHECK(inject==1);
                if (success) CHECK(!memcmp(candidate,expected.data,total));
                else CHECK(!renames);
            }
#endif
            int count=lab_diag.cr_align ? LIMIT:SHIFT_BAD;
            for (scenario=SECOND_SHORT;scenario<count;scenario++) {
                int reopen=scenario==SECOND_REOPEN || scenario==CARRY_REOPEN ||
                           scenario==SHIFT_REOPEN || scenario==SHIFT_AFTER_PAIR ||
                           scenario==SHIFT_BETWEEN_WRITES;
                int failure=scenario==SECOND_SHORT || scenario==SECOND_WRITE_SHORT ||
                            scenario==SHIFT_SHORT ? CR_IO :
                            (scenario==SECOND_STOP || scenario==SHIFT_STOP) ? -1 :
                            scenario==SHIFT_ID ? CR_CHANGED : CR_VERIFY;
                one(SUCCESS,cap,reopen?CR_SAVED:failure,"INJECT");
                CHECK(inject==1 && resumed==(reopen || scenario==SHIFT_ID));
                if (reopen) CHECK(!memcmp(candidate,expected.data,total));
                else CHECK(!renames);
            }
        }
    }
    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));
    CHECK(raw_hash==lab_sum(2166136261u,original.data,original.len));
    free(graded.data);free(original.data);free(expected.data);free(candidate);free(replacement);
    return 0;
}
