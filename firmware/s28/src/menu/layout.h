/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef S24_LAYOUT_H
#define S24_LAYOUT_H
static unsigned s24_order(unsigned x,int quick)
{
    unsigned n=quick?8:6, used=0;
    for (unsigned i=0;i<n;i++)
    {
        unsigned item=(x>>(i*3))&7;
        if ((!quick && item==7) || (used&(1u<<item)) || (x>>(3*n)))
            return quick?0xfac688u:0x2c688u;
        used|=1u<<item;
    }
    return x;
}
static unsigned s24_slot(unsigned order,int quick,unsigned pos)
{
    if (pos>=(quick?8u:6u)) return 0;
    return (s24_order(order,quick)>>(pos*3))&7;
}
static unsigned s24_swap(unsigned order,int quick,unsigned pos,int delta)
{
    unsigned n=quick?8:6, count=quick?8:7;
    if (pos>=n) return order;
    order=s24_order(order,quick);
    unsigned from=s24_slot(order,quick,pos),to=(from+count+(delta<0?-1:1))%count;
    for (unsigned i=0;i<n;i++)
        if (s24_slot(order,quick,i)==to)
            return order^((from^to)<<(3*pos))^((from^to)<<(3*i));
    return order^((from^to)<<(3*pos));
}
#endif
