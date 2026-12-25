// b22_engine: finite-shoe blackjack simulator with explicit rules, strategy overrides and block statistics.
// Build: g++ -O3 -march=native -std=c++17 -pthread b22_engine.cpp -o b22_engine
// All arguments are key=value. Output is JSON (mode=stats|count|replay) or a binary file (mode=path).
//
// Card codes: 1=ace, 2..9, 10=any ten-valued card. Money unit: one initial bet on one box.
// Deal order: box1, box2, dealer up, box1, box2, dealer hole. Boxes are played in seat order.
// Split order (split=seq): first child is completed before the second child gets its second card.
//             (split=both): both children get their second card at once (FreeBJ order).
// Cut card: a round starts only while remaining cards > cut; a started round is always finished.
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <map>
#include <string>
#include <vector>
#include <thread>
#include <algorithm>
#include <fstream>
#include <iostream>
#include <sstream>
using namespace std;
typedef uint64_t u64;

struct Rng{u64 s[4];
 static u64 sm(u64&x){u64 z=(x+=0x9e3779b97f4a7c15ULL);z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;z=(z^(z>>27))*0x94d049bb133111ebULL;return z^(z>>31);}
 void seed(u64 x){for(auto&v:s)v=sm(x);}
 static u64 rl(u64 x,int k){return(x<<k)|(x>>(64-k));}
 u64 next(){u64 r=rl(s[1]*5,7)*9,t=s[1]<<17;s[2]^=s[0];s[3]^=s[1];s[1]^=s[2];s[0]^=s[3];s[2]^=t;s[3]=rl(s[3],45);return r;}
 uint32_t below(uint32_t n){return(uint32_t)(((unsigned __int128)next()*n)>>64);}};

struct Cfg{int decks=6,h17=0,das=0,ls=0,rsa=0,hsa=0,maxh=4,boxes=2,cut=78,enhc=0,csm=0,splitboth=0,dealerall=0;double bj=1.5; // AUDIT: мёртвый флаг es удалён (никогда не парсился и не использовался)
 u64 seed=1,shoes=100000;int threads=2,batches=100;string ov="",mode="stats",out="",stream="";int rounds=0;};

// Strategy: Wizard of Odds "4-8 decks" charts (S17 and H17), read from bj_4d_s17.gif / bj_4d_h17.gif.
// AUDIT: добавлены отклонения по числу колод и ENHC (см. init); поля optimal/table
// честно маркируют, оптимальна ли применённая таблица для данной конфигурации.
// Codes: H hit, S stand, D double else hit, d double else stand, P split, p split only with DAS,
//        R surrender else hit (для пар: surrender, иначе обычная hard/soft логика),
//        r surrender else stand, Q surrender else split.
// Columns: 2 3 4 5 6 7 8 9 10 A
struct Strat{char hard[22][11],soft[22][11],pair[11][11];int optimal=0;string table;
 static void row(char*dst,const char*s){for(int i=0;i<9;i++)dst[i+2]=s[i];dst[1]=s[9];}
 void init(const Cfg&c){memset(hard,'S',sizeof hard);memset(soft,'S',sizeof soft);memset(pair,'S',sizeof pair);optimal=0;table.clear();
  for(int t=4;t<=8;t++)row(hard[t],"HHHHHHHHHH");
  row(hard[9],"HDDDDHHHHH");row(hard[10],"DDDDDDDDHH");row(hard[11],c.h17?"DDDDDDDDDD":"DDDDDDDDDH");
  row(hard[12],"HHSSSHHHHH");row(hard[13],"SSSSSHHHHH");row(hard[14],"SSSSSHHHHH");
  row(hard[15],c.h17?"SSSSSHHHRR":"SSSSSHHHRH");row(hard[16],"SSSSSHHRRR");
  for(int t=17;t<=21;t++)row(hard[t],"SSSSSSSSSS"); if(c.h17)row(hard[17],"SSSSSSSSSr");
  row(soft[12],"HHHHHHHHHH");// A,A that cannot be split: hit (chart text: double v6 only if drawing allowed)
  row(soft[13],"HHHDDHHHHH");row(soft[14],"HHHDDHHHHH");row(soft[15],"HHDDDHHHHH");row(soft[16],"HHDDDHHHHH");
  row(soft[17],"HDDDDHHHHH");row(soft[18],c.h17?"dddddSSHHH":"SddddSSHHH");
  row(soft[19],c.h17?"SSSSdSSSSS":"SSSSSSSSSS");row(soft[20],"SSSSSSSSSS");row(soft[21],"SSSSSSSSSS");
  for(int k=1;k<=10;k++)row(pair[k],"----------");
  row(pair[2],"ppPPPPHHHH");row(pair[3],"ppPPPPHHHH");row(pair[4],"HHHppHHHHH");row(pair[6],"pPPPPHHHHH");
  row(pair[7],"PPPPPPHHHH");row(pair[8],c.h17?"PPPPPPPPPQ":"PPPPPPPPPP");row(pair[9],"PPPPPSPPSS");row(pair[1],"PPPPPPPPPP");
  // AUDIT: отклонения по числу колод относительно 4-8D (только названные в источниках ячейки).
  // 2 колоды, S17/DAS/LS (blackjackstrategy.io double-deck chart; peakycasino DD guide):
  //   9v2 double, 11vA double, 7,7v8 и 6,6v7 split только с DAS ('p'), 16v9 hit вместо surrender.
  //   2D H17+DAS: 8,8vA split вместо surrender (без DAS остаётся Q).
  if(c.decks==2){hard[9][2]='D';hard[11][1]='D';if(!c.h17&&c.ls)hard[16][9]='H';pair[7][8]='p';pair[6][7]='p';if(c.h17&&c.das)pair[8][1]='P';}
  // 1 колода: только поименованные отклонения (countingedge SD guide; blackjackstrategy.io SD footnote):
  //   8v5,6 double, 9v2 double, 11vA double, 4,4v4 split с DAS, 7,7v10 surrender ('R' для пар).
  // Полной SD-таблицы здесь НЕТ — optimal=0 ниже, таблица помечена partial.
  if(c.decks==1){hard[8][5]='D';hard[8][6]='D';hard[9][2]='D';hard[11][1]='D';pair[4][4]='p';pair[7][10]='R';}
  // AUDIT: ENHC-отклонения Wizard of Odds (четыре ячейки lose-all ENHC + H17 11vA):
  //   11v10 double->hit, 8,8v10 split->hit, 8,8vA split->hit, A,A vA split->hit.
  //   '-' у пары = не сплитить, дальше обычная hard/soft логика (16v10/16vA -> hit/surrender по ls).
  if(c.enhc){if(hard[11][10]=='D')hard[11][10]='H';if(hard[11][1]=='D')hard[11][1]='H';pair[8][10]='-';pair[8][1]='-';pair[1][1]='-';}
  // AUDIT: маркировка оптимальности. 6:5 и ручные overrides оптимальными НЕ считаем.
  if(c.bj==1.5&&c.ov.empty()){
   if(c.decks>=4){optimal=1;table=string("WoO 4-8D ")+(c.h17?"H17":"S17")+(c.enhc?"+ENHC deviations":"");}
   else if(c.decks==2){optimal=1;table=string("WoO 4-8D + 2D deviations ")+(c.h17?"H17":"S17")+(c.enhc?"+ENHC":"");}
   else if(c.decks==1){optimal=0;table="WoO 4-8D + named 1D deviations (partial)";}
   else{optimal=0;table="WoO 4-8D (approx for 3D)";}
  }else{table=(c.bj!=1.5?"WoO 4-8D (6:5: not optimal)":"WoO 4-8D + overrides");}
  // overrides: e.g. "H11vA:D,S18v2:d,P88v10:R"
  stringstream ss(c.ov);string t;while(getline(ss,t,',')){if(t.empty())continue;size_t v=t.find('v'),q=t.find(':');
   if(v==string::npos||q==string::npos){fprintf(stderr,"bad override %s\n",t.c_str());exit(2);}
   int up=t.substr(v+1,q-v-1)=="A"?1:atoi(t.substr(v+1,q-v-1).c_str());int val=atoi(t.substr(1,v-1).c_str());char a=t[q+1];
   (t[0]=='H'?hard[val]:t[0]=='S'?soft[val]:pair[val])[up]=a;}}};

struct Shoe{vector<uint8_t>c;int pos=0,n=0;Rng*r=nullptr;const vector<uint8_t>*file=nullptr;size_t fp=0,stride=1;bool lazy=true;bool dry=false;int rc[8]={0};
 void init(int decks){c.clear();for(int d=0;d<decks;d++)for(int s=0;s<4;s++){for(int k=1;k<=9;k++)c.push_back(k);for(int j=0;j<4;j++)c.push_back(10);}n=c.size();pos=0;}
 void shuffle(){pos=0;memset(rc,0,sizeof rc);}
 // Lazy Fisher-Yates: position i is drawn uniformly from the not yet dealt cards.
 int draw(){if(file){int v=(*file)[fp];fp+=stride;if(fp>=file->size()){stride++;fp-=file->size();}return v;}
  if(pos>=n){dry=true;return 10;}
  if(lazy){int j=pos+r->below(n-pos);swap(c[pos],c[j]);}return c[pos++];}
 int left()const{return n-pos;}};

struct Hand{int low=0,ace=0,n=0,first=0;bool split=false,dbl=false,sur=false,done=false;
 void add(int k){low+=k;ace|=k==1;if(!n)first=k;n++;}
 int soft()const{return ace&&low<=11;}int val()const{return soft()?low+10:low;}};

struct Ev{int up,val;char soft,act;bool split;};
struct Round{double net[2];int cat[2];/*0 hit/stand/surrender 1 double 2 split*/bool dbj;vector<int>cards;vector<Ev>ev;int doubles=0,splits=0;bool sur[2];};

struct Table{Cfg c;Strat st;Shoe sh;bool log=false;Round*R=nullptr;
 int up=0,hole=0;
 int draw(){int k=sh.draw();if(log)R->cards.push_back(k);return k;}
 void note(const Hand&h,char a){if(log)R->ev.push_back({up,h.val(),(char)(h.soft()?'s':'h'),a,h.split});}
 // play one hand (and its split children) to the end
 void play(vector<Hand>&hs,size_t i,int box,bool first){
  for(;;){Hand&h=hs[i];int v=h.val();
   if(v>=21)return;
   bool pair=h.n==2&&h.low==2*h.first; bool two=h.n==2; bool aces=h.first==1;
   bool cansplit=pair&&(int)hs.size()<c.maxh&&!(aces&&h.split&&!c.rsa);
   if(h.split&&aces&&!c.hsa&&!(cansplit))return; // one card on split aces
   bool candbl=two&&(!h.split||c.das);
   char a=0;
   if(cansplit){char p=st.pair[h.first][up];if(p=='P'||(p=='p'&&c.das))a='P';else if(p=='Q'){a=(c.ls&&first)?'R':'P';}else if(p=='R'&&c.ls&&first)a='R';} // AUDIT: 'R' у пары — surrender, иначе фолбэк в hard/soft ниже
   if(!a){a=h.soft()?st.soft[v][up]:st.hard[v][up];
    if(a=='R')a=(c.ls&&first&&two)?'R':'H';
    if(a=='r')a=(c.ls&&first&&two)?'R':'S';
    if(a=='D')a=candbl?'D':'H';
    if(a=='d')a=candbl?'D':'S';}
   if(first){R->cat[box]=a=='D'?1:a=='P'?2:0;first=false;}
   note(h,a);
   if(a=='S')return;
   if(a=='R'){h.sur=true;R->sur[box]=true;return;}
   if(a=='H'){h.add(draw());continue;}
   if(a=='D'){h.dbl=true;R->doubles++;h.add(draw());return;}
   // split
   R->splits++;int k=h.first;Hand x;x.add(k);x.split=true;Hand y=x;
   if(c.splitboth){x.add(draw());y.add(draw());hs[i]=x;hs.push_back(y);size_t j=hs.size()-1;play(hs,i,box,false);play(hs,j,box,false);}
   else{x.add(draw());hs[i]=x;hs.push_back(y);size_t j=hs.size()-1;play(hs,i,box,false);hs[j].add(draw());play(hs,j,box,false);}
   return;}}
 void round(Round&r){R=&r;r.doubles=r.splits=0;r.cards.clear();r.ev.clear();r.sur[0]=r.sur[1]=false;int B=c.boxes;vector<Hand>hs[2];
  for(int b=0;b<B;b++){hs[b].reserve(8);hs[b].push_back(Hand());hs[b][0].add(draw());}
  up=draw();for(int b=0;b<B;b++)hs[b][0].add(draw());
  Hand d;d.add(up);if(!c.enhc){hole=draw();d.add(hole);}
  bool dbj=!c.enhc&&d.val()==21;r.cat[0]=r.cat[1]=0;bool live=false;bool nat[2]={0,0};
  for(int b=0;b<B;b++)nat[b]=hs[b][0].val()==21;
  if(!dbj)for(int b=0;b<B;b++)if(!nat[b])play(hs[b],0,b,true);
  for(int b=0;b<B;b++)for(auto&h:hs[b])if(!h.sur&&h.val()<=21&&!(nat[b]))live=true;
  if(c.enhc){d.add(draw());dbj=d.val()==21;}
  if(live||c.dealerall)while(d.val()<17||(d.val()==17&&d.soft()&&c.h17))d.add(draw());
  r.dbj=dbj;int dv=d.val();
  for(int b=0;b<B;b++){double u=0;
   if(nat[b])u=dbj?0:c.bj;
   else for(auto&h:hs[b]){double w=h.dbl?2:1;int v=h.val();
    if(h.sur)u-=0.5;else if(v>21)u-=w;else if(dbj)u-=w;else if(dv>21||v>dv)u+=w;else if(v<dv)u-=w;}
   r.net[b]=u;}
 }};

struct Acc{double n=0,s[2]={0},ss[2]={0},xy=0,shoes=0,dbj=0,dbl=0,spl=0;double hist[240]={0};double cat[3]={0},catsum[3]={0},cathist[3][240]={{0}};double pairh[480]={0};double dblwin=0,cards=0,sur=0;
 void add(const Acc&o){n+=o.n;for(int i=0;i<2;i++){s[i]+=o.s[i];ss[i]+=o.ss[i];}xy+=o.xy;shoes+=o.shoes;dbj+=o.dbj;dbl+=o.dbl;spl+=o.spl;cards+=o.cards;sur+=o.sur;
  for(int i=0;i<240;i++)hist[i]+=o.hist[i];for(int i=0;i<480;i++)pairh[i]+=o.pairh[i];for(int k=0;k<3;k++){cat[k]+=o.cat[k];catsum[k]+=o.catsum[k];for(int i=0;i<240;i++)cathist[k][i]+=o.cathist[k][i];}}};
struct Mom{double ev,var,cov;};
static Mom mom(const Acc&a,int B){double n=a.n;if(B==1){double m=a.s[0]/n;return{m,a.ss[0]/n-m*m,0};}
 double m1=a.s[0]/n,m2=a.s[1]/n;double m=(m1+m2)/2;return{m,(a.ss[0]/n-m1*m1+a.ss[1]/n-m2*m2)/2,a.xy/n-m1*m2};}

static void runstats(const Cfg&c){int T=c.threads,K=c.batches;vector<Acc>A(K);vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){Table tb;tb.c=c;tb.st.init(c);tb.sh.init(c.decks);Rng r;u64 z=c.seed*1000003ULL+k;r.seed(z);tb.sh.r=&r;Round q;Acc a;
   u64 S=c.shoes/K;for(u64 i=0;i<S;i++){tb.sh.shuffle();a.shoes++;
    do{if(c.csm)tb.sh.shuffle();int p0=tb.sh.pos;tb.round(q);a.cards+=tb.sh.pos-p0;a.n++;double p=0;
      for(int b=0;b<c.boxes;b++){double u=q.net[b];a.s[b]+=u;a.ss[b]+=u*u;p+=u;}
      if(c.boxes==2)a.xy+=q.net[0]*q.net[1];
      double u=q.net[0];double _hs=(c.bj==1.5?2.0:10.0);int _hi=(int)lround(u*_hs)+120;int _pi=(int)lround(p*_hs)+240;
      if(_hi>=0&&_hi<240&&_pi>=0&&_pi<480){a.hist[_hi]++;a.cathist[q.cat[0]][_hi]++;a.pairh[_pi]++;} // AUDIT: гистограммы и для bj!=1.5 (dist для 6:5 больше не пуст)
      a.cat[q.cat[0]]++;a.catsum[q.cat[0]]+=u;a.dbj+=q.dbj;a.dbl+=q.doubles;a.spl+=q.splits;a.sur+=q.sur[0];
     }while(c.csm?(a.n<(double)(i+1)*30):(tb.sh.left()>c.cut));}
   if(tb.sh.dry){fprintf(stderr,"shoe ran dry\n");exit(3);}
   A[k]=a;}});
 for(auto&x:th)x.join();Acc G;for(auto&a:A)G.add(a);Mom g=mom(G,c.boxes);
 // delete-one-batch jackknife; batches are groups of independent shoes
 double e2=0,v2=0,c2=0;vector<Mom>J;for(int k=0;k<K;k++){Acc a;for(int j=0;j<K;j++)if(j!=k)a.add(A[j]);J.push_back(mom(a,c.boxes));}
 double me=0,mv=0,mc=0;for(auto&j:J){me+=j.ev/K;mv+=j.var/K;mc+=j.cov/K;}for(auto&j:J){e2+=pow(j.ev-me,2);v2+=pow(j.var-mv,2);c2+=pow(j.cov-mc,2);}
 double f=(K-1.0)/K;
 {Strat _st;_st.init(c);printf("{\"decks\":%d,\"h17\":%d,\"das\":%d,\"ls\":%d,\"rsa\":%d,\"hsa\":%d,\"max_hands\":%d,\"boxes\":%d,\"cut_cards\":%d,\"csm\":%d,\"enhc\":%d,\"bj_pays\":%g,\"overrides\":\"%s\",\"strategy_table\":\"%s\",\"strategy_optimal\":%d,\"seed\":%llu,\"batches\":%d,",c.decks,c.h17,c.das,c.ls,c.rsa,c.hsa,c.maxh,c.boxes,c.cut,c.csm,c.enhc,c.bj,c.ov.c_str(),_st.table.c_str(),_st.optimal,(unsigned long long)c.seed,K);} // AUDIT: стратегия и её оптимальность в каждой строке
 printf("\"shoes\":%.0f,\"rounds\":%.0f,\"ev_per_box\":%.8f,\"se_ev\":%.8f,\"var_box\":%.8f,\"se_var\":%.8f,\"cov_boxes\":%.8f,\"se_cov\":%.8f,\"cards_per_round\":%.6f,\"doubles_per_round\":%.8f,\"splits_per_round\":%.8f,\"dealer_bj\":%.8f,\"surrender_box1\":%.8f,",G.shoes,G.n,g.ev,sqrt(f*e2),g.var,sqrt(f*v2),g.cov,sqrt(f*c2),G.cards/G.n,G.dbl/G.n,G.spl/G.n,G.dbj/G.n,G.sur/G.n);
 const char*nm[3]={"hit_stand_surrender","double","split"};printf("\"first_action\":{");for(int k=0;k<3;k++){printf("%s\"%s\":{\"share\":%.8f,\"mean\":%.8f,\"dist\":{",k?",":"",nm[k],G.cat[k]/G.n,G.cat[k]?G.catsum[k]/G.cat[k]:0);bool s=0;for(int i=0;i<240;i++)if(G.cathist[k][i]>0){printf("%s\"%g\":%.0f",s?",":"",(i-120)/(c.bj==1.5?2.0:10.0),G.cathist[k][i]);s=1;}printf("}}");}
 printf("},\"dist_box1\":{");bool s=0;for(int i=0;i<240;i++)if(G.hist[i]>0){printf("%s\"%g\":%.0f",s?",":"",(i-120)/(c.bj==1.5?2.0:10.0),G.hist[i]);s=1;}
 printf("},\"dist_round\":{");s=0;for(int i=0;i<480;i++)if(G.pairh[i]>0){printf("%s\"%g\":%.0f",s?",":"",(i-240)/(c.bj==1.5?2.0:10.0),G.pairh[i]);s=1;}printf("}}\n");}

// Counting mode: every system observes the same shoes, basic strategy is always played, box 1 only.
static const char*SYS[6]={"Hi-Lo","KO/REKO tags","Zen","Wong Halves","Hi-Opt II (no side count)","Hi-Opt I (no side count)"};
static const int TAG2[6][11]={ // doubled tags, index by card code (1=A..10=T)
 {0,-2,2,2,2,2,2,0,0,0,-2},{0,-2,2,2,2,2,2,2,0,0,-2},{0,-2,2,2,4,4,4,2,0,0,-4},{0,-2,1,2,2,3,2,1,0,-1,-2},{0,0,2,2,4,4,2,2,0,0,-4},{0,0,0,2,2,2,2,0,0,0,-2}};
static void runcount(const Cfg&c){int T=c.threads,K=c.batches;const int L=121;struct B{double n[6][L]={{0}},s[6][L]={{0}},q[6][L]={{0}};double r=0;};vector<B>A(K);vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){Table tb;tb.c=c;tb.c.boxes=1;tb.st.init(c);tb.sh.init(c.decks);Rng r;r.seed(c.seed*1000003ULL+k);tb.sh.r=&r;Round q;B&b=A[k];
   for(u64 i=0;i<c.shoes/K;i++){tb.sh.shuffle();int rc[6]={0};int p=0;
    do{int lf=tb.sh.left();int bin[6];for(int m=0;m<6;m++){double v;if(m==1)v=floor(rc[1]/2.0)-4*(c.decks-1);else v=floor(rc[m]/2.0/(lf/52.0));bin[m]=max(0,min(L-1,(int)v+60));}
     tb.round(q);b.r++;double u=q.net[0];for(int m=0;m<6;m++){b.n[m][bin[m]]++;b.s[m][bin[m]]+=u;b.q[m][bin[m]]+=u*u;}
     for(;p<tb.sh.pos;p++)for(int m=0;m<6;m++)rc[m]+=TAG2[m][tb.sh.c[p]];
    }while(tb.sh.left()>c.cut);}}});
 for(auto&x:th)x.join();
 {Strat _st;_st.init(c);printf("{\"decks\":%d,\"h17\":%d,\"das\":%d,\"ls\":%d,\"rsa\":%d,\"cut_cards\":%d,\"strategy_table\":\"%s\",\"strategy_optimal\":%d,\"shoes\":%llu,\"seed\":%llu,\"batches\":%d,\"bin_offset\":-60,\"systems\":[",c.decks,c.h17,c.das,c.ls,c.rsa,c.cut,_st.table.c_str(),_st.optimal,(unsigned long long)c.shoes,(unsigned long long)c.seed,K);} // AUDIT
 for(int m=0;m<6;m++)printf("%s\"%s\"",m?",":"",SYS[m]);printf("],\"data\":[");
 for(int k=0;k<K;k++){printf("%s[",k?",":"");for(int m=0;m<6;m++){printf("%s[",m?",":"");bool s=0;for(int i=0;i<L;i++)if(A[k].n[m][i]>0){printf("%s[%d,%.0f,%.1f,%.2f]",s?",":"",i-60,A[k].n[m][i],A[k].s[m][i],A[k].q[m][i]);s=1;}printf("]");}printf("]");}
 printf("]}\n");}

// Path mode: binary int16 records {shoe-start flag, floor Hi-Lo TC, 2*net box 1}
static void runpath(const Cfg&c){Table tb;tb.c=c;tb.c.boxes=1;tb.st.init(c);tb.sh.init(c.decks);Rng r;r.seed(c.seed);tb.sh.r=&r;Round q;FILE*f=fopen(c.out.c_str(),"wb");
 for(u64 i=0;i<c.shoes;i++){tb.sh.shuffle();int rc=0,p=0;bool st=true;do{int16_t o[3]={(int16_t)st,(int16_t)floor(rc/2.0/(tb.sh.left()/52.0)),0};tb.round(q);o[2]=(int16_t)lround(2*q.net[0]);fwrite(o,2,3,f);st=false;for(;p<tb.sh.pos;p++)rc+=TAG2[0][tb.sh.c[p]];}while(tb.sh.left()>c.cut);}fclose(f);}

static void pr(const Round&r,int B){printf("{\"cards\":[");for(size_t i=0;i<r.cards.size();i++)printf("%s%d",i?",":"",r.cards[i]);printf("],\"events\":[");for(size_t i=0;i<r.ev.size();i++)printf("%s{\"total\":%d,\"soft\":%s,\"up\":%d,\"after_split\":%s,\"action\":\"%c\"}",i?",":"",r.ev[i].val,r.ev[i].soft=='s'?"true":"false",r.ev[i].up,r.ev[i].split?"true":"false",r.ev[i].act);printf("],\"net\":[%g",r.net[0]);if(B==2)printf(",%g",r.net[1]);printf("]}");}
// Replay mode: cards come from a file (characters A,1-9,T), one endless stream, no reshuffle.
static void runreplay(const Cfg&c){ifstream in(c.stream);string s((istreambuf_iterator<char>(in)),{});vector<uint8_t>v;for(char x:s){if(x>='1'&&x<='9')v.push_back(x-'0');else if(x=='T')v.push_back(10);else if(x=='A')v.push_back(1);}
 Table tb;tb.c=c;tb.st.init(c);tb.sh.file=&v;tb.log=true;Round q;printf("[");for(int i=0;i<c.rounds;i++){tb.round(q);printf("%s",i?",\n":"");pr(q,c.boxes);}printf("]\n");}

int main(int n,char**a){Cfg c;for(int i=1;i<n;i++){string s=a[i];size_t e=s.find('=');string k=s.substr(0,e),v=s.substr(e+1);
  if(k=="decks")c.decks=stoi(v);else if(k=="h17")c.h17=stoi(v);else if(k=="das")c.das=stoi(v);else if(k=="ls")c.ls=stoi(v);else if(k=="rsa")c.rsa=stoi(v);else if(k=="hsa")c.hsa=stoi(v);else if(k=="maxh")c.maxh=stoi(v);else if(k=="boxes")c.boxes=stoi(v);else if(k=="cut")c.cut=stoi(v);else if(k=="enhc")c.enhc=stoi(v);else if(k=="csm")c.csm=stoi(v);else if(k=="split")c.splitboth=v=="both";else if(k=="dealerall")c.dealerall=stoi(v);else if(k=="bj")c.bj=stod(v);else if(k=="seed")c.seed=stoull(v);else if(k=="shoes")c.shoes=(u64)stod(v);else if(k=="threads")c.threads=stoi(v);else if(k=="batches")c.batches=stoi(v);else if(k=="ov")c.ov=v;else if(k=="mode")c.mode=v;else if(k=="out")c.out=v;else if(k=="stream")c.stream=v;else if(k=="rounds")c.rounds=stoi(v);else{fprintf(stderr,"unknown %s\n",k.c_str());return 2;}}
 if(c.mode=="stats")runstats(c);else if(c.mode=="count")runcount(c);else if(c.mode=="path")runpath(c);else if(c.mode=="replay")runreplay(c);return 0;}
