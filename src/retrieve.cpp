// Sentence retrieval by weighted word coverage, with a separate matched-answer requirement.
#include <algorithm>
#include <cstdio>
#include <cmath>
#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <string>
#include <memory>
#include <unordered_map>
#include <cstdint>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
using namespace std;
struct Word{int count,off,len;};
template<class T> T* mmap_read(const char* name, size_t &n){
 int fd=open(name,O_RDONLY);
 if(fd<0)exit(2);
 struct stat st{};fstat(fd,&st);n=st.st_size/sizeof(T);
 void *p=mmap(nullptr,st.st_size,PROT_READ,MAP_PRIVATE,fd,0);close(fd);
 if(p==MAP_FAILED)exit(3);
 return (T*)p;
}
struct Match{float score;int id;};
int main(){
 ios::sync_with_stdio(false);cin.tie(nullptr);
 size_t total=0,z;auto loc=mmap_read<uint64_t>("kb/locations",total);auto postings=mmap_read<uint8_t>("kb/postings",z);
 ifstream list("kb/dict");
 unordered_map<string,Word> dict;string key,query;Word e;
 while(list>>key>>e.count>>e.off>>e.len)dict.emplace(key,e);
 auto read=[&](string s){
  vector<Word> v;istringstream input(s);string word;
  while(input>>word){
   auto it=dict.find(word);if(it!=dict.end()&&it->second.count<500000)v.push_back(it->second);
  }
  sort(v.begin(),v.end(),[](auto a, auto b){return a.count<b.count;});return v;
 };
 auto weight=[&](Word w){return min(7.,log(double(total)/w.count));};
 auto each=[&](Word w,auto f){
   uint32_t id=0,delta=0,shift=0;
   for(int i=w.off;i<w.off+w.len;i++){
    uint8_t c=postings[i];delta|=(c&127)<<shift;
    if(c&128){shift+=7;continue;}
    id+=delta;delta=0;shift=0;f(id);
   }
 };
 vector<float> queryscore(total),answerscore(total);
 vector<int> qids,ids;
 while(getline(cin,query)){
  istringstream line(query);string part;getline(line,part,'\t');
  auto context=read(part);float norm=0;
  for(auto w:context){
   float gain=weight(w);norm+=gain;
   each(w,[&](int id){if(!queryscore[id])qids.push_back(id);queryscore[id]+=gain;});
  }
  while(getline(line,part,'\t')){
   auto option=read(part);float base=0;
   for(auto w:option){
    float gain=weight(w);base+=gain;
    each(w,[&](int id){
      if(!queryscore[id])return;
      if(!answerscore[id])ids.push_back(id);
      answerscore[id]+=gain;
    });
   }
   Match best[5]{};
   for(int id:ids){
    float q=queryscore[id],a=answerscore[id];
    float x=q/max(1.f,norm),y=a/max(1.f,base);
    float value=(x*y*(q+2.f)*(.7f+.3f*y))/(1.f+.0015f*float(loc[id]-loc[id-1]));
    if(value>best[4].score){
     int j=4;while(j&&value>best[j-1].score){best[j]=best[j-1];j--;}
     best[j]={value,id};
    }
    answerscore[id]=0;
   }
   ids.clear();
   float result=best[0].score+.33f*best[1].score+.22f*best[2].score+.13f*best[3].score+.1f*best[4].score;
   cout<<result<<' '<<best[0].id<<' ';
  }
  cout<<endl;
  for(auto id:qids)queryscore[id]=0;
  qids.clear();
 }
}
