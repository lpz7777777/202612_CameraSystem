/* For the 8 vertical butterflies, max squared norm < 501/1000.
 * If E < floor(499 * (8q-1)^2 / 1000), then by Cauchy-Schwarz
 * |v| < 4q-1/2 before rounding. Quantized output must be zero,
 * even on the negative side. The limit never exceeds 32447.
 * Pick the smallest divisor, using conservative 8q even if 16q. */
#ifdef __arm__
      if (ci>=3) ERREXIT(cinfo,JERR_COMPONENT_COUNT);
      for (int x=2;x<8;x++) {
        unsigned q=32;
        for (int y=0;y<8;y++) {
          unsigned step=qtbl->quantval[8*y+x];
          if (step<q) q=step;
        }
        unsigned edge=8*q-1;
        fdct->prune[ci][x-2]=(unsigned short)(edge*edge*499/1000);
      }
#endif
