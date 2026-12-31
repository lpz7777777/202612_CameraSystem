// SPDX-License-Identifier: GPL-2.0-or-later
// Trace-only. No pixel buffers or keys are written to disk.
#include <cstdint>
#include <algorithm>
#include <cstdio>
#include <vector>
#include <set>
static std::vector<uint64_t> trace;
#include <unordered_map>
using U=uint64_t;
struct Sim {
    U tags[4096]={},key[4097]={};
    unsigned prev[4097]={},next[4097]={};
    unsigned fast=0,full=0,n=0;
    std::unordered_map<U,unsigned> location;
    void sample(U k,unsigned size) {
        unsigned idx=(k*(U)0x9e3779b97f4a7c15ULL)>>52;
        idx&=size-1;
        fast+=tags[idx]==k;
        tags[idx]=k;
        auto it=location.find(k);
        unsigned i;
        if(it==location.end()){
            if(n<size)i=++n;
            else {i=prev[0];location.erase(key[i]);}
            location[k]=i;
            key[i]=k;
        }else{
            ++full;
            i=it->second;
            if(i==next[0])return;
        }
        if(prev[i]||next[i]){
            next[prev[i]]=next[i];
            prev[next[i]]=prev[i];
        }
        prev[i]=0;next[i]=next[0];
        prev[next[0]]=i;next[0]=i;
    }
};
static U xortags[3][2048]={};
static unsigned xorhits[3]={};
static Sim caches[3][3];
static unsigned total=0,active=0,glow=0,adj[3]={},unique=0;
static U prior[3]={};
static uint8_t seen[(1<<24)/8]={};
extern "C" void ingest(const uint32_t *src,const int32_t *detail,const int32_t *spread,int n,int gain,const uint32_t *light){
 for(int i=0;i<n;i++){
   unsigned x=src[i],rgb=x&0xffffff;
   int halo=0;
   if(spread){
     ++active;
     unsigned peak=std::max({x&255,(x>>8)&255,(x>>16)&255});
     int l=((light[peak]&65535)*(light[x>>24]>>16)+2048)>>12;
     halo=(std::max(0,spread[i]-l)*gain+2048)>>12;
     glow+=halo!=0;
   }
   ++total;
   unsigned mask=1u<<(rgb&7);
   if(!(seen[rgb>>3]&mask)){seen[rgb>>3]|=mask;++unique;}
   unsigned id=x^(x>>11); id^=id>>17;
   for(unsigned j=0;j<3;j++){
       auto &tag=xortags[j][id&((512u<<j)-1)];
       xorhits[j]+=tag==(U(x)+1);
       tag=U(x)+1;
   }
   U base=(U(1)<<63)|rgb;
   U h=base|(U(halo)<<24);
   U keys[3]={base,h,h|(U(uint16_t(detail[i]>>16))<<40)};
   trace.push_back(keys[2]);
   for(int t=0;t<3;t++){
      adj[t]+=keys[t]==prior[t];
      prior[t]=keys[t];
      for(int j=0;j<3;j++)caches[t][j].sample(keys[t],(512u<<j));
   }
 }
}
extern "C" int finish(int frame){
 printf("FRAME %d pixels %u active %u glow %u distinct_rgb %u\n",frame,total,active,glow,unique);
 for(int t=0;t<3;t++) for(int j=0;j<3;j++){
    Sim &s=caches[t][j];
    printf("CACHE %d %d %u %u %u\n",t,8<<j,adj[t],s.fast,s.full);
 }
 for(unsigned j=0;j<3;j++)printf("XOR %u %u\n",8u<<j,xorhits[j]);
 // Maximise the number of retained intervals. A miss may bypass this cache.
 for(int t=0;t<3;t++){
    std::vector<unsigned> next(total);
    unsigned distinct=0;
    {
      std::unordered_map<U,unsigned> last;
      U mask=t==0?0xffffffULL:t==1?0xffffffffffULL:~U(0);
      for(unsigned j=total;j-->0;){
        auto at=last.emplace(trace[j]&mask,total).first;
        next[j]=at->second;
        at->second=j;
      }
      distinct=last.size();
    }
    for(unsigned cap : {512u,1024u,2048u}){
        std::set<unsigned> active;
        unsigned hits=0;
        for(unsigned j=0;j<total;++j){
            if(!active.empty()&&*active.begin()==j){
                active.erase(active.begin()); ++hits;
            }
            if(next[j]==total)continue;
            if(active.size()==cap){
               auto far=--active.end();
               if(*far<next[j])continue;
               active.erase(far);
            }
            active.insert(next[j]);
        }
        printf("ORACLE %d %u %u %u\n",t,cap/64,hits,distinct);
    }
 }
 return total;
}
