#!/usr/bin/env python3
"""Run the S15 burst fixture on S16's centralized worker gate.
Only temporary QEMU sources are modified. No direct card access.
"""
import os
import s15_queue as burst


def inject(tree):
    p=tree/"src/lab.inc"
    text=p.read_text()
    tag="    qtest_stage = 3;"
    assert text.count(tag)==1
    # S16 yields the LCD to Canon during the shot. Leave enough idle
    # time after menu exit for the fixture's initial standby screenshot.
    delay="msleep(1100); /* real watcher"
    assert text.count(delay)==1
    demand="""extern int qtest_flex(void);
    extern int qtest_cpu(void);
    if (!qtest_flex() || !qtest_cpu()) {qtest_stage=43;return;}
    msleep(3000); /* real watcher"""
    p.write_text("volatile int qtest_pause,qtest_checkpoint,qtest_p0,qtest_p1;\n"+
                 text.replace(tag,burst.BURST).replace(delay,demand))
    # Exercise both lazily allocated tables on the throwaway build.
    with (tree/"src/flexinfo.c").open("a") as f:
        f.write("""
int qtest_flex(void)
{
    info_elem_t *p=info_add_item();
    if (!p) return 0;
    info_free_item(p);
    return 1;
}
""")
    with (tree/"src/tasks.c").open("a") as f:
        f.write("""
int qtest_cpu(void)
{
    task_load_update_request=1;
    for (int i=0;i<30 && !tskmon_task_loads;i++) msleep(100);
    return !!tskmon_task_loads;
}
""")
    p=tree/"src/runtime.inc"
    text=p.read_text()
    if "static unsigned rt_blocked(int commit)" in text:
        gate="static unsigned rt_blocked(int commit)\n{"
        pause="    if (qtest_pause) return ST_PLAYBACK;"
    else:
        gate="static int rt_can_develop(int commit)\n{"
        pause="    if (qtest_pause) return 0;"
    assert text.count(gate)==1
    p.write_text(text.replace(gate,gate+"\n"+pause))
    p=tree/"src/pause.inc"
    text=p.read_text()
    checkpoint="    lab_release(f);\n    if (!lab_sized"
    if checkpoint not in text:
        checkpoint=checkpoint.replace("if (!lab_sized","if (lab_abort(token) || !lab_sized")
    release="static int lab_release_needed(void)\n{"
    assert text.count(release)==text.count(checkpoint)==1
    p.write_text(text.replace(release,release+"\n    if (qtest_pause) return 1;")
                 .replace(checkpoint,"    lab_release(f);\n    qtest_checkpoint++;\n"+checkpoint.split("\n")[1]))


if __name__=="__main__":
    os.environ.setdefault("STUDIO_S15_RELEASE","s16")
    assert os.environ["STUDIO_S15_RELEASE"] in ("s16","s17")
    burst.inject=inject
    burst.main()
