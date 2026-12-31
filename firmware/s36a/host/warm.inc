    saved36=trace36;
    memset(&trace36,0,sizeof(trace36));
    fake36[0]=0xff4241fc;fake36[3]=0xff4241ac;
    s36_edge(0);assert(trace36.last&(1u<<7));
    fake36[1]=0xff2c3018;
    s36_edge(0);assert(!(trace36.last&(1u<<7)) && (trace36.last&(1u<<30)));
    fake36[2]=0xff2c301c;
    s36_edge(0);assert((trace36.last&(1u<<7)) && (trace36.last&(1u<<29)));
    fake36[3]=0xff2c3020;
    s36_edge(0);assert(!(trace36.last&(1u<<7)));
    fake36[0]=0xff2c3014;
    s36_edge(0);assert(trace36.last&(1u<<24));
    for (unsigned n=0;n<10;n++){
       fake36[4]=1+n;
       s36_edge(0);s36_edge(0);
    }
    fake36[4]=0x04000000;s36_edge(0);
    assert(trace36.changes==7 && trace36.overflow==3 && trace36.counters[6][1]==7);
    memset(fake36,0,sizeof(fake36));
    trace36=saved36;
    puts("PASS cold, warm, torn callback pairs and bounded retained count");
