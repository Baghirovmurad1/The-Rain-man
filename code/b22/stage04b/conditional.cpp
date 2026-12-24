// Supplemental fresh-shoe check. Condition on each unordered initial hand
// whose first action differs. Every pair of policies uses the same suffix.
#define STAGE04B_SECONDARY
#include "experiment.cpp"
int main(int argc,char **argv){
 if(argc!=4)return 2;
 load_charts(argv[1]);
 const int K=200, n=10000, threads=stoi(argv[3]);
 vector<string> keys;
 for(int u=1;u<=10;u++)for(int a=1;a<=10;a++)for(int b=a;b<=10;b++){
  Hand h;h.add(a);h.add(b);if(h.val()==21)continue;
  auto response=[&](Strat& s){
   if(a==b && (s.pair[a][u]=='P'||s.pair[a][u]=='p'))return 'P';
   char c=(h.soft()?s.soft[h.val()]:s.hard[h.val()])[u];
   return c=='R'?'H':c;
  };
  if(response(policies[0])!=response(policies[1]))keys.push_back(string()+codes[a]+codes[u]+codes[b]);
 }
 if(keys.size()!=7)abort();
 ofstream f(argv[2]);
 f<<"prefix,batch,seed,draws,net2_B,net2_C,net2_E,net2_X\n";
 struct Stats{long long B=0,C=0,E=0,X=0;};
 vector<Stats> result(K*keys.size());atomic<int> nextjob{0};vector<thread> pool;
 for(int worker=0;worker<threads;worker++)pool.emplace_back([&]{
  for(;;){
   int j=nextjob++;if(j>=(int)result.size())break;
   int k=j%K,ix=j/K; auto &stats=result[j];Rng rng;rng.seed(1000003ULL*(41044001+ix)+k);
   Shoe start;start.init(6);auto deck=start.c;
   for(int i=0;i<3;i++){
    int rank=codes.find(keys[ix][i]);auto it=find(start.c.begin()+i,start.c.end(),rank);
    iter_swap(start.c.begin()+i,it);
   }
   Table us,eu;setup(us,1,2,0);setup(eu,1,3,1);Round r,s;
   for(int i=0;i<n;i++){
    deck=start.c;
    for(int pos=311;pos>3;pos--)swap(deck[pos],deck[3+uniform(rng,pos-2)]);
    us.sh.c=eu.sh.c=deck;us.sh.pos=eu.sh.pos=0;
    us.round(r);eu.round(s);if(us.sh.dry||eu.sh.dry)abort();
    stats.B+=r.ledger[0].net2();stats.C+=s.ledger[0].net2();
    stats.E+=r.ledger[0].settle(r.dbj,1).net2();stats.X+=s.ledger[0].settle(s.dbj,1).net2();
   }
  }
 });
 for(auto& t:pool)t.join();
 for(int j=0;j<(int)result.size();j++){
  auto &v=result[j];
  f<<keys[j/K]<<','<<j%K<<','<<41044001+j/K<<','<<n<<','<<v.B<<','<<v.C<<','<<v.E<<','<<v.X<<'\n';
 }
 return 0;
}
