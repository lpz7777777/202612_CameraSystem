/* Two normal 64 KiB pages leave 1530 KiB in this synthetic allocator.
 * This is the actual first expansion point measured on IMG_3199. */
    scenario=BASE;
    budget=fallback=studio_lab_io=0;
    lab_spare.stream=(struct lab_arena){0};
    physical=(1530+128)*1024;
    ui_tests();
    for (int mode=0;mode<2;mode++) {
        if (!mode) CHECK(studio_art_take(4096));
        lent_reads=0;
        one(SUCCESS,65536,CR_SAVED,"1530KiB");
        if (!mode) { CHECK(slv_art_lease==1);studio_art_release(); }
        guard_test();
        CHECK(!!lent_reads==mode);
        CHECK(!memcmp(candidate,expected.data,total));
        CHECK(lab_diag.cr_free==1530 && lab_diag.cr_stop==(mode?34u:2u));
        CHECK(lab_diag.cr_batch==(mode?4u:2u) && lab_diag.cr_pages==lab_diag.cr_batch);
        CHECK(obs.verify_bytes==total && obs.write_bytes==total && alloc_calls==1);
        printf("S31 %u %u %u %u %u %u %u %u %u\n",lab_diag.cr_pages,
              lab_diag.cr_build_runs,lab_diag.cr_verify_runs,obs.switches,obs.check_switch,
              obs.reads,obs.writes,obs.verify_reads,total);
    }
    if (atoi(argv[4])) {
        for (exercise=1;exercise<LOAN_CASES;exercise++) {
            int code=(exercise==SHORT_TAIL || exercise==WRITE_TAIL)?CR_IO:
                (exercise==STOP_TAIL || exercise==VERIFY_STOP)?-1:
                (exercise==BAD_TAIL || exercise==VERIFY_TAIL)?CR_VERIFY:CR_SAVED;
            one(SUCCESS,65536,code,"LOAN");
            CHECK(inject==1);
            guard_test();
            if (code==CR_SAVED) {
                CHECK(!memcmp(candidate,expected.data,total));
                if (exercise!=PAUSE_TAIL) CHECK(lab_diag.cr_pages==2);
            } else CHECK(!renames);
            menu_shown=lv=0;
        }
        exercise=NORMAL;
        studio_lab_io=4;
        one(SUCCESS,65536,CR_SAVED,"MANUAL");
        CHECK(lab_diag.cr_pages==2 && lab_diag.cr_stop==2);
        studio_lab_io=0;
        for (unsigned cap=8192;cap<=65536;cap*=2) {
            for (unsigned np=2;np<=8;np++) {
                physical=1540*1024+np*cap+2048;
                one(SUCCESS,cap,CR_SAVED,"DEPTH+LOAN");
                CHECK(lab_diag.cr_pages==MIN(np+2u,8u));
                CHECK(!memcmp(candidate,expected.data,total));
                guard_test();
            }
        }
    }
