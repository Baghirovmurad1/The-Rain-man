// Compile with a private, patched copy of B22 on the include path.
#define main b22_cli_main
#include "b22_engine.cpp"
#undef main
#include <array>
#include <atomic>
#include <stdexcept>
using namespace std;
static const string arms="AHBCEDXYF", codes="-A23456789T";
static const char* windows[]={"cut78","first","cut156","fixed"};
// Share a trajectory only for charts proven equal and identical card protocols.
static const int path_id[]={0,1,2,3,2,2,3,2,2};
static const int settle_id[]={0,0,0,0,1,1,1,0,2};
static const int policy_id[]={0,0,0,1,0,2,1,2,0};
Strat policies[3];
Cfg config(int boxes,int path){
 Cfg c; c.decks=6; c.h17=0; c.das=1; c.ls=c.es=c.rsa=c.hsa=c.csm=c.splitboth=c.dealerall=0;
 c.boxes=boxes; c.cut=78; c.bj=1.5; c.maxh=4; c.enhc=path>=2;
 return c;
}
void load_charts(const string& file){
 // Compare every effective action (including double fallbacks) with B22.
 Strat base; base.init(config(1,0));
 for(auto &s:policies) s=base;
 ifstream f(file);int chart,k;string row;char kind;int n=0,diffs=0;
 while(f>>chart>>kind>>k>>row){
  if(chart<0||chart>2||row.size()!=10)abort();
  auto cells=[&](Strat& s){return kind=='H'?s.hard[k]:kind=='S'?s.soft[k]:s.pair[k];};
  for(int u=1;u<=10;u++){
   char a=cells(base)[u];
   if(kind=='P') a=(a=='p'||a=='P')?'P':'-';
   else if(a=='R') a='H';
   if(a!=row[u-1]){
    if(chart!=1||(u!=1&&u!=10))throw runtime_error("unexpected chart difference");
    diffs++;
   }
   cells(policies[chart])[u]=row[u-1];
   n++;
  }
 }
 if(n!=1080||diffs!=4)throw runtime_error("incomplete policy");
 policies[0]=base;
}
void setup(Table& t,int boxes,int path,int chart){
 t.c=config(boxes,path); t.st=policies[chart]; t.blind=path==1;
 t.stage04b=true;t.sh.lazy=false;t.sh.init(6);
}
void show(const Ledger& x){
 cout<<"{\"initial\":1,\"split\":"<<x.split<<",\"doubles\":"<<x.doubles
     <<",\"bust\":"<<x.bust<<",\"returned\":"<<x.returned<<",\"lost\":"<<x.lost
     <<",\"profit_2\":"<<x.profit2<<",\"net_2\":"<<x.net2()<<"}";
}
void fixtures(){
 int boxes;char arm;string cards;
 while(cin>>arm>>boxes>>cards){
  auto a=arms.find(arm);if(a==string::npos||boxes<1||boxes>2)abort();
  Table t;setup(t,boxes,path_id[a],policy_id[a]);t.log=true;
  t.sh.c.clear();for(char c:cards){auto k=codes.find(c);if(k>10||!k)abort();t.sh.c.push_back(k);}
  t.sh.n=cards.size();Round q;t.round(q);if(t.sh.dry)throw runtime_error("dry fixture");
  cout<<"{\"cards\":\""<<cards.substr(0,t.sh.pos)<<"\",\"events\":[";
  bool comma=false;
  for(auto e:q.ev){
   if(comma)cout<<",";
   cout<<"["<<e.val<<","<<(e.soft=='s')<<","<<e.up<<","<<e.split<<",\""<<e.act<<"\"]";
   comma=true;
  }
  cout<<"],\"bj\":"<<q.dbj<<",\"ledger\":[";
  for(int b=0;b<boxes;b++){if(b)cout<<",";show(q.ledger[b].settle(q.dbj,settle_id[a]));}
  cout<<"]}\n";
 }
}
struct Totals{
 long long split=0,dbl=0,bust=0,lost=0,profit2=0,refund=0,bbrefund=0;
 void add(const Ledger& x,bool bj){
  split+=x.split;dbl+=x.doubles;bust+=x.bust;lost+=x.lost;profit2+=x.profit2;
  if(bj && x.lost){
   refund+=x.lost-x.settle(true,1).lost;
   bbrefund+=x.lost-x.settle(true,2).lost;
  }
 }
 void merge(const Totals& o){
  split+=o.split;dbl+=o.dbl;bust+=o.bust;lost+=o.lost;profit2+=o.profit2;
  refund+=o.refund;bbrefund+=o.bbrefund;
 }
};
struct Sum{
 long long rounds=0,cards=0,dbj=0;Totals box[2];
 void merge(const Sum& o,int b){
  rounds+=o.rounds;cards+=o.cards;dbj+=o.dbj;
  for(int i=0;i<b;i++)box[i].merge(o.box[i]);
 }
};
struct Batch{Sum path[4][4];};
static uint32_t uniform(Rng &rng,uint32_t n){
 u64 x=rng.next(),t=u64(-u64(n))%n;
 while(x<t)x=rng.next();
 return x%n;
}
void batch(Batch& out,int boxes,int k,int shoes,u64 seed,const string& record){
 Rng rng;rng.seed(seed*1000003ULL+k);
 Table tb[4];for(int j=0;j<4;j++)setup(tb[j],boxes,j,j==3);
 Shoe sorted;sorted.init(6);auto deck=sorted.c;Round q;
 ofstream trace;
 if(k==0)trace.open(record);
 for(int i=0;i<shoes;i++){
  deck=sorted.c;
  for(int j=311;j>0;j--)swap(deck[j],deck[uniform(rng,j+1)]);
  if(!k && i<256){for(auto c:deck)trace<<codes[c];trace<<'\n';}
  for(int j=0;j<4;j++){
   Table& t=tb[j]; t.sh.c=deck;t.sh.pos=0;
   Sum acc;int fixed=boxes==1?32:21;
   do{
    int before=t.sh.pos;
    t.round(q);if(t.sh.dry)throw runtime_error("dry shoe");
    acc.rounds++;acc.cards=t.sh.pos;acc.dbj+=q.dbj;
    for(int b=0;b<boxes;b++)acc.box[b].add(q.ledger[b],q.dbj);
    if(acc.rounds==1)out.path[j][1].merge(acc,boxes);
    if(before<156 && t.sh.pos>=156)out.path[j][2].merge(acc,boxes);
    if(acc.rounds==fixed)out.path[j][3].merge(acc,boxes);
    if(before<234 && t.sh.pos>=234)out.path[j][0].merge(acc,boxes);
   }while(t.sh.left()>78||acc.rounds<fixed);
  }
 }
}
#ifndef STAGE04B_SECONDARY
int main(int argc,char**argv){
 if(argc<3)return 2;
 load_charts(argv[1]);
 if(string(argv[2])=="test"){fixtures();return 0;}
 if(argc!=9)return 2;
 int boxes=stoi(argv[2]),K=stoi(argv[3]),n=stoi(argv[4]),threads=stoi(argv[6]);
 u64 seed=stoull(argv[5]);
 if(boxes<1||boxes>2||K<2||n<1||threads<1)abort();
 vector<Batch> result(K);vector<thread> pool;atomic<int> counter{0};
 for(int i=0;i<threads;i++)pool.emplace_back([&]{
  for(;;){int k=counter++;if(k>=K)break;batch(result[k],boxes,k,n,seed,argv[8]);}
 });
 for(auto& t:pool)t.join();
 ofstream f(argv[7]);if(!f)abort();
 f<<"boxes,batch,seed,shoes,window,arm,rounds,cards,dealer_bj,box,initial,split,doubles,bust,returned,lost,profit_2,net_2\n";
 for(int k=0;k<K;k++)for(int w=0;w<4;w++)for(size_t a=0;a<arms.size();a++){
  Sum& s=result[k].path[path_id[a]][w];
  for(int b=0;b<boxes;b++){
   Totals& x=s.box[b];
   auto lost=x.lost-(settle_id[a]==1?x.refund:settle_id[a]==2?x.bbrefund:0);
   auto returned=s.rounds+x.split+x.dbl-lost;
   f<<boxes<<','<<k<<','<<seed<<','<<n<<','<<windows[w]<<','<<arms[a]<<','<<s.rounds
    <<','<<s.cards<<','<<s.dbj<<','<<b+1<<','<<s.rounds<<','<<x.split<<','<<x.dbl<<','
    <<x.bust<<','<<returned<<','<<lost<<','<<x.profit2<<','<<x.profit2-2*lost<<'\n';
  }
 }
 if(!f)abort();
}
#endif
