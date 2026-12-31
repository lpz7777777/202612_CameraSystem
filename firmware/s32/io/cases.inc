/* Additional probes for the paired auto path. */
        for (exercise=101;exercise<=111;exercise++) {
            int expected_code=exercise==101 || exercise==106 ? CR_IO :
                exercise==102 || exercise==109 || exercise==110 ? CR_VERIFY :
                exercise==103 || exercise==108 ? -1 : CR_SAVED;
            one(SUCCESS,65536,expected_code,"S32");
            CHECK(inject==1);
            guard_test();
            if (expected_code==CR_SAVED) CHECK(!memcmp(candidate,expected.data,total));
            else CHECK(!renames);
        }
        exercise=0;
        scenario=SPLIT;
        CHECK(studio_art_take(4096));
        one(SUCCESS,65536,CR_SAVED,"SPLIT_NO_LOAN");
        CHECK(lab_diag.cr_stop==2 && obs.largest<=65536 && !memcmp(candidate,expected.data,total));
        studio_art_release();
        one(SUCCESS,65536,CR_SAVED,"SPLIT_LOAN");
        CHECK(lab_diag.cr_stop==98 && obs.largest>65536 && !memcmp(candidate,expected.data,total));
        guard_test();
        scenario=BASE;
