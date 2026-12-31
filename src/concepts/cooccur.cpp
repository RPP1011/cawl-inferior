#include <vector>
#include <iostream>
#include <sstream>
#include <algorithm>
#include <cmath>
#include <string>
using namespace std;
int main(){
 ios::sync_with_stdio(false); int n,N; cin>>n>>N;
 vector<int> freq(n);
 for(auto&x:freq)cin>>x;
 vector<vector<int>> by(n),rows;
 string line; getline(cin,line);
 for(int i=0;i<N;i++){
   getline(cin,line); istringstream ss(line); vector<int> row;int t;
   while(ss>>t){row.push_back(t);by[t].push_back(i);}
   rows.push_back(row);
 }
 cout<<"[";
 vector<int> count(n);vector<int> touched;
 for(int i=0;i<n;i++){
   touched.clear();
   for(int k:by[i])for(int j:rows[k])if(j!=i&&count[j]++==0)touched.push_back(j);
   vector<pair<double,int>> scores;
   for(int j:touched){
     int b=count[j];count[j]=0;
     if(b<3)continue;
     double lift=(b*double(N))/(double(freq[i])*freq[j]);
     if(lift<3)continue;
     double certainty=log(lift)/log(260)*sqrt(b/(b+6.0));
     scores.push_back({min(1.,certainty),j});
   }
   sort(scores.rbegin(),scores.rend());
   if(i)cout<<",";
   cout<<"[";
   for(int k=0;k<min(38,int(scores.size()));k++){
      if(k)cout<<",";
      cout<<scores[k].second<<","<<int(round(scores[k].first*1000));
   }
   cout<<"]";
 }
 cout<<"]\n";
}
