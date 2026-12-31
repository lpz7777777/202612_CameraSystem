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
        printf("TRACE %u %u %u %u %u %u %u %u %u %u %u\n",cap,obs.switches,
            obs.unaligned,obs.unaligned_write,obs.reads,obs.writes,obs.verify_reads,
            obs.write_bytes,obs.verify_bytes,obs.verify_input,lab_diag.cr_pairs);
        if (atoi(argv[4])) {
            for (scenario=SECOND_SHORT;scenario<LIMIT;scenario++) {
                int reopen=scenario==SECOND_REOPEN || scenario==CARRY_REOPEN;
                int failure=scenario==SECOND_SHORT || scenario==SECOND_WRITE_SHORT
                        ? CR_IO : scenario==SECOND_STOP ? -1 : CR_VERIFY;
                one(SUCCESS,cap,reopen?CR_SAVED:failure,"INJECT");
                CHECK(inject==1 && resumed==reopen);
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
