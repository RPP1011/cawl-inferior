// Compact inverted file for a plain text library. One posting per word per sentence.
// Uses vocabulary IDs, never task IDs. Python does scoring at query time.
#include <algorithm>
#include <iostream>
#include <fstream>
#include <vector>
#include <string>
#include <cstring>
#include <array>
#include <cstdint>
#include <unordered_map>
using namespace std;
struct term {vector<unsigned char> delta; uint32_t last=0, count=0;};
void append(term &t,uint32_t n){
 if(t.last==n)return;
 uint32_t d=n-t.last; t.last=n; ++t.count;
 while(d>=128){t.delta.push_back((d&127)|128);d>>=7;}
 t.delta.push_back(d);
}
string stem(string s){
 auto ends=[&](const char*p){int n=strlen(p);return s.size()>=n&&s.compare(s.size()-n,n,p)==0;};
 if(s.size()>4&&ends("ies")) return s.substr(0,s.size()-3)+"y";
 if(s.size()>4&&ends("s")&&!ends("ss")&&!ends("is")&&!ends("us"))s.pop_back();
 if(s.size()>5&&ends("ing"))s.resize(s.size()-3);
 else if(s.size()>4&&ends("ed"))s.resize(s.size()-2);
 if(s.size()>4&&ends("e"))s.pop_back();
 if(s.size()>3&&s.back()==s[s.size()-2])s.pop_back();
 return s;
}
int main(){
 ios::sync_with_stdio(false);cin.tie(nullptr);
 unordered_map<string,term> index;index.reserve(850000);
 ifstream stop("kb/stop");string w;
 while(stop>>w)index[w].last=UINT32_MAX;
 uint32_t n=0;string s;
 ofstream raw("kb/sentences"),pos("kb/locations",ios::binary);
 uint64_t off=0;pos.write((char*)&off,8);
 while(getline(cin,s)){
  if(s.size()<20||s.size()>550||s.find("http")!=string::npos||s.find('?')!=string::npos)continue;
  ++n;
  for(size_t i=0;i<s.size();){
   size_t j=i;
   while(j<s.size()&&isalpha((unsigned char)s[j]))++j;
   if(j>=i+3&&j-i<=26){
    string word=s.substr(i,j-i);for(char&c:word)c=tolower((unsigned char)c);
    auto &p=index[stem(word)];
    if(p.last!=UINT32_MAX)append(p,n);
   }
   i=j+1;
  }
  raw<<s<<'\n';off+=s.size()+1;pos.write((char*)&off,8);
  if(n%1000000==0)cerr<<n<<" sentences, "<<index.size()<<" terms\n";
 }
 ofstream binary("kb/postings",ios::binary),lex("kb/dict");off=0;
 vector<string> keys;for(auto&it:index)if(it.second.count>=3)keys.push_back(it.first);sort(keys.begin(),keys.end());
 for(auto &key:keys){
  auto &p=index[key];lex<<key<<' '<<p.count<<' '<<off<<' '<<p.delta.size()<<'\n';
  binary.write((const char*)p.delta.data(),p.delta.size());off+=p.delta.size();
 }
 cerr<<"indexed "<<n<<" sentences\n";
}
