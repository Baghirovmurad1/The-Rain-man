// b22_engine: finite-shoe blackjack simulator with explicit rules, strategy overrides and block statistics.
// Build: g++ -O3 -march=native -std=c++17 -pthread b22_engine.cpp -o b22_engine
// All arguments are key=value. Output is JSON (mode=stats|count|replay|batches|paired|diverge|cellev|cutdiag) or a binary file (mode=path).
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

struct Cfg{int decks=6,h17=0,das=0,ls=0,es=0,rsa=0,hsa=0,maxh=4,boxes=2,cut=78,enhc=0,csm=0,splitboth=0,dealerall=0;double bj=1.5;
 u64 seed=1,shoes=100000;int threads=2,batches=100;string ov="",mode="stats",out="",stream="";int rounds=0;
 // ---- Stage 04B additions -------------------------------------------------------
 // timing=0: the dealer takes the hole card before the player acts.
 // timing=1: the dealer's second card is taken after all player actions.
 // peek=1:   a dealer blackjack found at once ends the round before any player action.
 // settle:   how a dealer blackjack settles the box.
 //             0 all wagers exposed (ENHC)   loss = B + V
 //             1 strict original bet only    loss = max(B, 1)          (OBO)
 //             2 OBBO, one unit per live hand  loss = B + L
 //             3 BB+1, busted bets plus one    loss = B + (L ? 1 : 0)
 //           W = all wagers on the box, B = wagers of busted hands, V = wagers of live
 //           hands, L = number of live hands, nsur = surrendered hands, tbl = W-0.5*nsur.
 //           loss is clamped into [0.5*nsur, tbl] and returned = tbl - loss.
 // arm:      optional shorthand A,H,B,C,E,D that sets timing, peek and settle together.
 int timing=0,peek=1,settle=0,ledger=0;string arm="";bool s4b_explicit=false;
 // ---- Stage 04B experiment modes, ported from the scratch engine ---------------
 // arms=    comma separated list of arms for mode=paired
 // polfile= policy table used for the arm being played (overrides the built-in chart)
 // polC/polD= policy files for arms C and D in paired and diverge modes
 // divA/divB= the two arms compared in mode=diverge
 // cell*=   the decision cell evaluated in mode=cellev
 // settle=  when given explicitly, overrides the settlement implied by the arm
 //           (settle_override records that it was given)
 string arms="",polfile="",polA="",polB="",ovA="",ovB="";
 int obo=0,policy=0,bb=0,settle_override=0;
 int cell_kind=0,cell_val=0,cell_up=0;char cell_a1='S',cell_a2='H';};

// Stage 04B arm shorthand.  A: hole card plus peek.  H: hole card, no peek.  B: no
// hole card, all wagers exposed.  C: as B, with a policy supplied by the caller.  E: no
// hole card, strict original bet only.  D: as E, with a policy supplied by the caller.
static void applyArm(Cfg&c){
 if(c.arm.empty())return;
 int keep_settle=c.settle;
 c.timing=0;c.peek=1;c.obo=0;c.policy=0;c.enhc=0;c.settle=0;
 if(c.arm=="A"){c.timing=0;c.peek=1;c.settle=0;}
 else if(c.arm=="H"){c.timing=0;c.peek=0;c.settle=0;}
 else if(c.arm=="B"){c.timing=1;c.peek=0;c.settle=0;}
 else if(c.arm=="C"){c.timing=1;c.peek=0;c.settle=0;c.policy=1;}
 else if(c.arm=="E"){c.timing=1;c.peek=0;c.settle=1;}
 else if(c.arm=="D"){c.timing=1;c.peek=0;c.settle=1;c.policy=2;}
 else {fprintf(stderr,"unknown arm %s\n",c.arm.c_str());exit(2);}
 // An explicit settle= key wins over the settlement implied by the arm.
 if(c.settle_override)c.settle=keep_settle;
 c.obo=(c.settle==1);c.enhc=(c.timing==1);}

// Strategy: Wizard of Odds "4-8 decks" charts (S17 and H17), read from bj_4d_s17.gif / bj_4d_h17.gif.
// Codes: H hit, S stand, D double else hit, d double else stand, P split, p split only with DAS,
//        R surrender else hit, r surrender else stand, Q surrender else split.
// Columns: 2 3 4 5 6 7 8 9 10 A
struct Strat{char hard[22][11],soft[22][11],pair[11][11];
 // A policy table read from JSON, replacing the built-in American chart.
 void loadPolicy(const string&path);
 // Single-cell overrides applied on top of whatever chart is loaded.
 void applyOverrides(const string&ov);
 static void row(char*dst,const char*s){for(int i=0;i<9;i++)dst[i+2]=s[i];dst[1]=s[9];}
 void init(const Cfg&c){memset(this,'S',sizeof *this);
  for(int t=4;t<=8;t++)row(hard[t],"HHHHHHHHHH");
  row(hard[9],"HDDDDHHHHH");row(hard[10],"DDDDDDDDHH");row(hard[11],c.h17?"DDDDDDDDDD":"DDDDDDDDDH");
  row(hard[12],"HHSSSHHHHH");row(hard[13],"SSSSSHHHHH");row(hard[14],"SSSSSHHHHH");
  row(hard[15],c.h17?"SSSSSHHHRR":"SSSSSHHHRH");row(hard[16],"SSSSSHHRRR");
  for(int t=17;t<=21;t++)row(hard[t],"SSSSSSSSSS");
  if(c.h17)row(hard[17],"SSSSSSSSSr");
  row(soft[12],"HHHHHHHHHH");// A,A that cannot be split: hit (chart text: double v6 only if drawing allowed)
  row(soft[13],"HHHDDHHHHH");row(soft[14],"HHHDDHHHHH");row(soft[15],"HHDDDHHHHH");row(soft[16],"HHDDDHHHHH");
  row(soft[17],"HDDDDHHHHH");row(soft[18],c.h17?"dddddSSHHH":"SddddSSHHH");
  row(soft[19],c.h17?"SSSSdSSSSS":"SSSSSSSSSS");row(soft[20],"SSSSSSSSSS");row(soft[21],"SSSSSSSSSS");
  for(int k=1;k<=10;k++)row(pair[k],"----------");
  row(pair[2],"ppPPPPHHHH");row(pair[3],"ppPPPPHHHH");row(pair[4],"HHHppHHHHH");row(pair[6],"pPPPPHHHHH");
  row(pair[7],"PPPPPPHHHH");row(pair[8],c.h17?"PPPPPPPPPQ":"PPPPPPPPPP");row(pair[9],"PPPPPSPPSS");row(pair[1],"PPPPPPPPPP");
  // overrides: e.g. "H11vA:D,S18v2:d,P88v10:R"
  stringstream ss(c.ov);string t;while(getline(ss,t,',')){if(t.empty())continue;size_t v=t.find('v'),q=t.find(':');
   if(v==string::npos||q==string::npos){fprintf(stderr,"bad override %s\n",t.c_str());exit(2);}
   int up=t.substr(v+1,q-v-1)=="A"?1:atoi(t.substr(v+1,q-v-1).c_str());int val=atoi(t.substr(1,v-1).c_str());char a=t[q+1];
   (t[0]=='H'?hard[val]:t[0]=='S'?soft[val]:pair[val])[up]=a;}}};

// Load a policy table from JSON: {"hard":[22 strings of length 11],
// "soft":[22 strings of length 11], "pair":[11 strings of length 11]}.
// Index is the dealer upcard (1 = ace, 2..9, 10 = ten); '-' means no pair row.
void Strat::loadPolicy(const string&path){
 ifstream f(path); if(!f){fprintf(stderr,"cannot open policy %s\n",path.c_str());exit(2);}
 string s((istreambuf_iterator<char>(f)),istreambuf_iterator<char>());
 auto grab=[&](const char*key)->vector<string>{
  string ks=string("\"")+key+"\""; size_t a=s.find(ks);
  if(a==string::npos){fprintf(stderr,"missing %s\n",key);exit(2);}
  size_t q2=a+ks.size(); while(q2<s.size()&&(s[q2]==' '||s[q2]==':'||s[q2]=='\n'||s[q2]=='\t'||s[q2]=='\r'))q2++;
  if(q2>=s.size()||s[q2]!='['){fprintf(stderr,"policy %s: no array for %s\n",path.c_str(),key);exit(2);} a=q2-1;
  a=s.find('[',a); size_t b=s.find(']',a); string body=s.substr(a+1,b-a-1);
  vector<string>out; size_t p=0;
  while((p=body.find('"',p))!=string::npos){size_t q=body.find('"',p+1); out.push_back(body.substr(p+1,q-p-1)); p=q+1;}
  return out;};
 vector<string>H=grab("hard"),S=grab("soft"),P=grab("pair");
 if(H.size()<22||S.size()<22||P.size()<11){fprintf(stderr,"policy %s: bad table sizes %zu %zu %zu\n",path.c_str(),H.size(),S.size(),P.size());exit(2);}
 for(int t=0;t<22;t++){if(H[t].size()<11||S[t].size()<11){fprintf(stderr,"policy %s: short row %d\n",path.c_str(),t);exit(2);}
  for(int u=1;u<=10;u++){hard[t][u]=H[t][u];soft[t][u]=S[t][u];}}
 for(int k=1;k<=10;k++){if(P[k].size()<11){fprintf(stderr,"policy %s: short pair row %d\n",path.c_str(),k);exit(2);}for(int u=1;u<=10;u++)pair[k][u]=P[k][u];}}

// Overrides such as "H11v10:H,S18vA:D,P8v10:H". Codes as in the chart; '-' clears a pair
// row so the hard total is used instead.
void Strat::applyOverrides(const string&ov){
 if(ov.empty())return;
 stringstream ss(ov);string t;
 while(getline(ss,t,',')){if(t.empty())continue;
  size_t v=t.find('v'),q=t.find(':');
  if(v==string::npos||q==string::npos||v==0||q<=v+1||q+1>=t.size()){fprintf(stderr,"bad override %s\n",t.c_str());exit(2);}
  int up=t.substr(v+1,q-v-1)=="A"?1:atoi(t.substr(v+1,q-v-1).c_str());
  if(up<1||up>10){fprintf(stderr,"bad override upcard in %s\n",t.c_str());exit(2);}
  int val=atoi(t.substr(1,v-1).c_str());char a=t[q+1];
  char kind=t[0];
  if(kind=='H'){if(val<4||val>21){fprintf(stderr,"bad hard total in %s\n",t.c_str());exit(2);}hard[val][up]=a;}
  else if(kind=='S'){if(val<12||val>21){fprintf(stderr,"bad soft total in %s\n",t.c_str());exit(2);}soft[val][up]=a;}
  else if(kind=='P'){if(val<1||val>10){fprintf(stderr,"bad pair in %s\n",t.c_str());exit(2);}pair[val][up]=a;}
  else {fprintf(stderr,"bad override kind %s\n",t.c_str());exit(2);}}}

struct Shoe{vector<uint8_t>c;int pos=0,n=0;Rng*r=nullptr;const vector<uint8_t>*file=nullptr;size_t fp=0,stride=1;bool lazy=true;bool dry=false;int rc[8]={0};
 void init(int decks){c.clear();for(int d=0;d<decks;d++)for(int s=0;s<4;s++){for(int k=1;k<=9;k++)c.push_back(k);for(int j=0;j<4;j++)c.push_back(10);}n=c.size();pos=0;}
 void shuffle(){pos=0;memset(rc,0,sizeof rc);}
 // Full Fisher-Yates shuffle of the whole vector from the generator. Used to materialize
 // a shoe exactly once so that several arms can then read the same card sequence.
 void materialize(){for(int i=n-1;i>0;i--){int j=(int)r->below((uint32_t)(i+1));swap(c[i],c[j]);}pos=0;}
 // Lazy Fisher-Yates: position i is drawn uniformly from the not yet dealt cards.
 int draw(){if(file){int v=(*file)[fp];fp+=stride;if(fp>=file->size()){stride++;fp-=file->size();}return v;}
  if(pos>=n){dry=true;return 10;}
  if(lazy){int j=pos+r->below(n-pos);swap(c[pos],c[j]);}return c[pos++];}
 int left()const{return n-pos;}};

struct Hand{int low=0,ace=0,n=0,first=0;bool split=false,dbl=false,sur=false,done=false;
 void add(int k){low+=k;ace|=k==1;if(!n)first=k;n++;}
 int soft()const{return ace&&low<=11;}int val()const{return soft()?low+10:low;}bool natural()const{return n==2&&ace&&low==11;}};

struct Ev{int up,val;char soft,act;bool split;int hand;int pair;};
struct Round{double net[2];int cat[2];/*0 hit/stand/surrender 1 double 2 split*/bool dbj;vector<int>cards;vector<Ev>ev;int doubles=0,splits=0;bool sur[2];
 // Stage 04B per-box ledger and the early-peek flag.
 bool dbj_early=false;
 double led_init[2]={{0}},led_split[2]={{0}},led_dbl[2]={{0}},led_ret[2]={{0}},led_loss[2]={{0}};
 int led_hands[2]={{0}};
 // Inputs of the exact dealer-blackjack decomposition, filled only on dealer-blackjack
 // rounds where the player does not hold a natural:
 //   dbj_W = all wagers on the box (surrenders at half a unit),
 //   dbj_B = wagers of hands that had already busted,
 //   dbj_obo = what strict OBO would take from this box: one original bet.
 double dbj_W[2]={{0}},dbj_B[2]={{0}},dbj_obo[2]={{0}};bool dbj_has[2]={{false}};};

struct Table{Cfg c;Strat st;Shoe sh;bool log=false;Round*R=nullptr;
 int up=0,hole=0;
 // Used only by mode=cellev to force one decision. force_on is false everywhere else.
 bool force_on=false;int f_kind=0,f_val=0,f_up=0;char f_act=0;bool forced_used=false;
 int draw(){int k=sh.draw();if(log)R->cards.push_back(k);return k;}
 void note(const Hand&h,char a){if(log)R->ev.push_back({up,h.val(),(char)(h.soft()?'s':'h'),a,h.split,0,(h.n==2&&h.low==2*h.first)?h.first:0});}
 // play one hand (and its split children) to the end
 void play(vector<Hand>&hs,size_t i,int box,bool first){
  for(;;){Hand&h=hs[i];int v=h.val();
   if(v>=21)return;
   bool pair=h.n==2&&h.low==2*h.first; bool two=h.n==2; bool aces=h.first==1;
   bool cansplit=pair&&(int)hs.size()<c.maxh&&!(aces&&h.split&&!c.rsa);
   if(h.split&&aces&&!c.hsa&&!(cansplit))return; // one card on split aces
   bool candbl=two&&(!h.split||c.das);
   char a=0;
   if(cansplit){char p=st.pair[h.first][up];if(p=='P'||(p=='p'&&c.das))a='P';else if(p=='Q'){a=(c.ls&&first)?'R':'P';}}
   if(!a){a=h.soft()?st.soft[v][up]:st.hard[v][up];
    if(a=='R')a=(c.ls&&first&&two)?'R':'H';
    if(a=='r')a=(c.ls&&first&&two)?'R':'S';
    if(a=='D')a=candbl?'D':'H';
    if(a=='d')a=candbl?'D':'S';}
   if(first&&force_on&&!forced_used){
    int kk=0,vv=v;
    if(pair){kk=3;vv=h.first;}
    else if(h.soft()){kk=2;}
    else kk=1;
    if(kk==f_kind&&vv==f_val&&up==f_up){
     // a forced split is only legal when the table rules allow a split here
     if(!(f_act=='P'&&!cansplit)){a=f_act;forced_used=true;}}}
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
  r.dbj_early=false;
  for(int b=0;b<2;b++){r.dbj_W[b]=0;r.dbj_B[b]=0;r.dbj_obo[b]=0;r.dbj_has[b]=false;}
  for(int b=0;b<2;b++){r.led_init[b]=1;r.led_split[b]=0;r.led_dbl[b]=0;r.led_ret[b]=0;r.led_loss[b]=0;r.led_hands[b]=0;}
  for(int b=0;b<B;b++){hs[b].reserve(8);hs[b].push_back(Hand());hs[b][0].add(draw());}
  up=draw();for(int b=0;b<B;b++)hs[b][0].add(draw());
  Hand d;d.add(up);
  // Stage 04B: the dealer's second card is taken at the start only when timing==0.
  if(c.timing==0){hole=draw();d.add(hole);}
  // peek decides only whether a dealer blackjack ends the round before the player acts.
  bool dbj_early=(c.timing==0&&c.peek&&d.val()==21);
  r.dbj_early=dbj_early;
  r.cat[0]=r.cat[1]=0;bool live=false;bool nat[2]={0,0};
  for(int b=0;b<B;b++)nat[b]=hs[b][0].natural();
  if(!dbj_early)for(int b=0;b<B;b++)if(!nat[b])play(hs[b],0,b,true);
  for(int b=0;b<B;b++)for(auto&h:hs[b])if(!h.sur&&h.val()<=21&&!(nat[b]))live=true;
  if(c.timing==1){hole=draw();d.add(hole);}    // dealer's second card after the player acts
  bool dbj=d.val()==21;                        // true two-card 21, whether or not revealed early
  if(c.timing==1){if(live||c.dealerall)while(d.val()<17||(d.val()==17&&d.soft()&&c.h17))d.add(draw());}
  else {if(!dbj_early&&(live||c.dealerall))while(d.val()<17||(d.val()==17&&d.soft()&&c.h17))d.add(draw());}
  r.dbj=dbj;int dv=d.val();
  for(int b=0;b<B;b++){double u=0,loss=0,returned=0;int hands=0,dbls=0;
   if(nat[b]){u=dbj?0:c.bj;}
   else{
    double W=0,Bw=0,V=0;int L=0,nsur=0;
    vector<double>w(hs[b].size());vector<bool>bust(hs[b].size());
    for(size_t i=0;i<hs[b].size();i++){Hand&h=hs[b][i];w[i]=h.dbl?2:1;bust[i]=h.val()>21;hands++;if(h.dbl)dbls++;
     W+=w[i];if(h.sur){nsur++;continue;}if(bust[i])Bw+=w[i];else{V+=w[i];L++;}}
    if(!dbj){
     for(size_t i=0;i<hs[b].size();i++){Hand&h=hs[b][i];double ww=w[i];int v=h.val();
      if(h.sur){u-=0.5;loss+=0.5;}
      else if(bust[i]){u-=ww;loss+=ww;}
      else if(dv>21||v>dv)u+=ww;
      else if(v<dv){u-=ww;loss+=ww;}}
    }else{
     // Busted wagers are accumulated in Bw in every mode; what the settlement mode
     // decides is whether they are finally lost to the dealer blackjack. Under strict
     // OBO the box loses exactly one original bet and every other wager is returned,
     // including wagers on hands that already busted. Primary sources: Wizard of Odds,
     // Australian Blackjack, "OBO (Dealer takes original bets only): this is equivalent
     // to the American rule where the dealer peeks for blackjack"; Interblock Blackjack
     // Game Description, Washington State Gambling Commission, section 3.8.
     double tbl=W-nsur*0.5,tot;
     if(c.settle==0)tot=Bw+V;                    // all wagers exposed (ENHC)
     else if(c.settle==1)tot=1.0;                // strict original bet only (OBO)
     else if(c.settle==2)tot=Bw+L;               // OBBO, one unit per live hand
     else tot=Bw+(L>0?1.0:0.0);                  // BB+1, busted bets plus one unit
     if(tot>tbl)tot=tbl;
     if(tot<nsur*0.5)tot=nsur*0.5;
     u-=tot;loss+=tot;returned=tbl-tot;
     double obo_tot=1.0;if(obo_tot>tbl)obo_tot=tbl;if(obo_tot<nsur*0.5)obo_tot=nsur*0.5;
    r.dbj_W[b]=tbl;r.dbj_B[b]=Bw;r.dbj_obo[b]=obo_tot;r.dbj_has[b]=true;}
    r.led_hands[b]=hands;r.led_dbl[b]=dbls;r.led_split[b]=hands-1;r.led_ret[b]=returned;r.led_loss[b]=loss;}
   r.net[b]=u;}
 }};

struct Acc{double n=0,s[2]={0},ss[2]={0},xy=0,shoes=0,dbj=0,dbl=0,spl=0;double hist[80]={0};double cat[3]={0},catsum[3]={0},cathist[3][80]={{0}};double pairh[160]={0};double dblwin=0,cards=0,sur=0;
 // Stake-based accumulators. tot_rounds counts original stakes (rounds x boxes) and
 // tot_net the total net in units of one original stake, so the pooled estimator of the
 // report is tot_net/tot_rounds.
 double tot_rounds=0,tot_net=0,led_init=0,led_split=0,led_dbl=0,led_ret=0,led_loss=0,dbj_rounds=0,dbj_loss_extra=0;
 // Exact dealer-blackjack decomposition accumulators, measured per box on dealer
 // blackjack rounds without a player natural. In expectation per original stake:
 //   H - A = -dbj_wager_excess / stakes
 //   E - B = (dbj_wager_excess - dbj_obo_excess) / stakes
 //   E - A = -dbj_obo_excess / stakes
 double dbj_wager_excess=0,dbj_obo_excess=0,dbj_wager_excess_sq=0,dbj_obo_excess_sq=0;
 void add(const Acc&o){n+=o.n;for(int i=0;i<2;i++){s[i]+=o.s[i];ss[i]+=o.ss[i];}xy+=o.xy;shoes+=o.shoes;dbj+=o.dbj;dbl+=o.dbl;spl+=o.spl;cards+=o.cards;sur+=o.sur;
  for(int i=0;i<80;i++)hist[i]+=o.hist[i];
  for(int i=0;i<160;i++)pairh[i]+=o.pairh[i];
  for(int k=0;k<3;k++){cat[k]+=o.cat[k];catsum[k]+=o.catsum[k];for(int i=0;i<80;i++)cathist[k][i]+=o.cathist[k][i];}
  tot_rounds+=o.tot_rounds;tot_net+=o.tot_net;led_init+=o.led_init;led_split+=o.led_split;led_dbl+=o.led_dbl;led_ret+=o.led_ret;led_loss+=o.led_loss;dbj_rounds+=o.dbj_rounds;dbj_loss_extra+=o.dbj_loss_extra;
  dbj_wager_excess+=o.dbj_wager_excess;dbj_obo_excess+=o.dbj_obo_excess;dbj_wager_excess_sq+=o.dbj_wager_excess_sq;dbj_obo_excess_sq+=o.dbj_obo_excess_sq;}};
struct Mom{double ev,var,cov;};
static Mom mom(const Acc&a,int B){double n=a.n;if(B==1){double m=a.s[0]/n;return{m,a.ss[0]/n-m*m,0};}
 double m1=a.s[0]/n,m2=a.s[1]/n;double m=(m1+m2)/2;return{m,(a.ss[0]/n-m1*m1+a.ss[1]/n-m2*m2)/2,a.xy/n-m1*m2};}

static void runstats(const Cfg&c){int T=c.threads,K=c.batches;vector<Acc>A(K);vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){Table tb;tb.c=c;tb.st.init(c);tb.sh.init(c.decks);Rng r;u64 z=c.seed*1000003ULL+k;r.seed(z);tb.sh.r=&r;Round q;Acc a;
   u64 S=c.shoes/K;for(u64 i=0;i<S;i++){tb.sh.shuffle();a.shoes++;
    do{if(c.csm)tb.sh.shuffle();int p0=tb.sh.pos;tb.round(q);a.cards+=tb.sh.pos-p0;a.n++;double p=0;
      for(int b=0;b<c.boxes;b++){double u=q.net[b];a.s[b]+=u;a.ss[b]+=u*u;p+=u;}
      if(c.boxes==2)a.xy+=q.net[0]*q.net[1];
      double u=q.net[0];int h=(int)lround(u*(c.bj==1.5?2:10));if(c.bj==1.5){a.hist[h+40]++;a.cathist[q.cat[0]][h+40]++;a.pairh[(int)lround(p*2)+80]++;}
      a.cat[q.cat[0]]++;a.catsum[q.cat[0]]+=u;a.dbj+=q.dbj;a.dbl+=q.doubles;a.spl+=q.splits;a.sur+=q.sur[0];
     }while(c.csm?(a.n<(double)(i+1)*30):(tb.sh.left()>c.cut));}
   if(tb.sh.dry){fprintf(stderr,"shoe ran dry\n");exit(3);}
   A[k]=a;}});
 for(auto&x:th)x.join();
 Acc G;for(auto&a:A)G.add(a);
 Mom g=mom(G,c.boxes);
 // delete-one-batch jackknife; batches are groups of independent shoes
 double e2=0,v2=0,c2=0;vector<Mom>J;for(int k=0;k<K;k++){Acc a;for(int j=0;j<K;j++)if(j!=k)a.add(A[j]);J.push_back(mom(a,c.boxes));}
 double me=0,mv=0,mc=0;for(auto&j:J){me+=j.ev/K;mv+=j.var/K;mc+=j.cov/K;}for(auto&j:J){e2+=pow(j.ev-me,2);v2+=pow(j.var-mv,2);c2+=pow(j.cov-mc,2);}
 double f=(K-1.0)/K;
 printf("{\"decks\":%d,\"h17\":%d,\"das\":%d,\"ls\":%d,\"rsa\":%d,\"hsa\":%d,\"max_hands\":%d,\"boxes\":%d,\"cut_cards\":%d,\"csm\":%d,\"enhc\":%d,\"bj_pays\":%g,\"overrides\":\"%s\",\"seed\":%llu,\"batches\":%d,",c.decks,c.h17,c.das,c.ls,c.rsa,c.hsa,c.maxh,c.boxes,c.cut,c.csm,c.enhc,c.bj,c.ov.c_str(),(unsigned long long)c.seed,K);
 printf("\"shoes\":%.0f,\"rounds\":%.0f,\"ev_per_box\":%.8f,\"se_ev\":%.8f,\"var_box\":%.8f,\"se_var\":%.8f,\"cov_boxes\":%.8f,\"se_cov\":%.8f,\"cards_per_round\":%.6f,\"doubles_per_round\":%.8f,\"splits_per_round\":%.8f,\"dealer_bj\":%.8f,\"surrender_box1\":%.8f,",G.shoes,G.n,g.ev,sqrt(f*e2),g.var,sqrt(f*v2),g.cov,sqrt(f*c2),G.cards/G.n,G.dbl/G.n,G.spl/G.n,G.dbj/G.n,G.sur/G.n);
 const char*nm[3]={"hit_stand_surrender","double","split"};printf("\"first_action\":{");for(int k=0;k<3;k++){printf("%s\"%s\":{\"share\":%.8f,\"mean\":%.8f,\"dist\":{",k?",":"",nm[k],G.cat[k]/G.n,G.cat[k]?G.catsum[k]/G.cat[k]:0);bool s=0;for(int i=0;i<80;i++)if(G.cathist[k][i]>0){printf("%s\"%g\":%.0f",s?",":"",(i-40)/2.0,G.cathist[k][i]);s=1;}printf("}}");}
 printf("},\"dist_box1\":{");bool s=0;for(int i=0;i<80;i++)if(G.hist[i]>0){printf("%s\"%g\":%.0f",s?",":"",(i-40)/2.0,G.hist[i]);s=1;}
 printf("},\"dist_round\":{");s=0;for(int i=0;i<160;i++)if(G.pairh[i]>0){printf("%s\"%g\":%.0f",s?",":"",(i-80)/2.0,G.pairh[i]);s=1;}printf("}}\n");}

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
 printf("{\"decks\":%d,\"h17\":%d,\"das\":%d,\"ls\":%d,\"rsa\":%d,\"cut_cards\":%d,\"shoes\":%llu,\"seed\":%llu,\"batches\":%d,\"bin_offset\":-60,\"systems\":[",c.decks,c.h17,c.das,c.ls,c.rsa,c.cut,(unsigned long long)c.shoes,(unsigned long long)c.seed,K);
 for(int m=0;m<6;m++)printf("%s\"%s\"",m?",":"",SYS[m]);
 printf("],\"data\":[");
 for(int k=0;k<K;k++){printf("%s[",k?",":"");for(int m=0;m<6;m++){printf("%s[",m?",":"");bool s=0;for(int i=0;i<L;i++)if(A[k].n[m][i]>0){printf("%s[%d,%.0f,%.1f,%.2f]",s?",":"",i-60,A[k].n[m][i],A[k].s[m][i],A[k].q[m][i]);s=1;}printf("]");}printf("]");}
 printf("]}\n");}

// Path mode: binary int16 records {shoe-start flag, floor Hi-Lo TC, 2*net box 1}
static void runpath(const Cfg&c){Table tb;tb.c=c;tb.c.boxes=1;tb.st.init(c);tb.sh.init(c.decks);Rng r;r.seed(c.seed);tb.sh.r=&r;Round q;
 if(c.out.empty()){fprintf(stderr,"mode=path needs out=<filename>\n");exit(2);}
 FILE*f=fopen(c.out.c_str(),"wb");
 if(!f){fprintf(stderr,"cannot write %s\n",c.out.c_str());exit(2);}
 for(u64 i=0;i<c.shoes;i++){tb.sh.shuffle();int rc=0,p=0;bool st=true;do{int16_t o[3]={(int16_t)st,(int16_t)floor(rc/2.0/(tb.sh.left()/52.0)),0};tb.round(q);o[2]=(int16_t)lround(2*q.net[0]);fwrite(o,2,3,f);st=false;for(;p<tb.sh.pos;p++)rc+=TAG2[0][tb.sh.c[p]];}while(tb.sh.left()>c.cut);}fclose(f);}

static void pr(const Round&r,int B,int led){printf("{\"cards\":[");for(size_t i=0;i<r.cards.size();i++)printf("%s%d",i?",":"",r.cards[i]);printf("],\"events\":[");for(size_t i=0;i<r.ev.size();i++)printf("%s{\"total\":%d,\"soft\":%s,\"up\":%d,\"after_split\":%s,\"action\":\"%c\"}",i?",":"",r.ev[i].val,r.ev[i].soft=='s'?"true":"false",r.ev[i].up,r.ev[i].split?"true":"false",r.ev[i].act);printf("]");
 if(led){printf(",\"ledger\":[");for(int b=0;b<B;b++)printf("%s{\"initial\":%.0f,\"split_stakes\":%.0f,\"double_stakes\":%.0f,\"returned\":%.0f,\"finalized_losses\":%g,\"net\":%g,\"hands\":%d}",b?",":"",r.led_init[b],r.led_split[b],r.led_dbl[b],r.led_ret[b],r.led_loss[b],r.net[b],r.led_hands[b]);printf("]");}
 printf(",\"net\":[%g",r.net[0]);if(B==2)printf(",%g",r.net[1]);printf("]");
 if(led)printf(",\"dealer_bj\":%s",r.dbj?"true":"false");
 printf("}");}
// Replay mode: cards come from a file (characters A,1-9,T), one endless stream, no reshuffle.
// Forward declaration: mode=replay builds its table through setupTable, which is defined
// further down with the other Stage 04B helpers.
static void setupTable(Table&tb,const Cfg&c);

static void runreplay(const Cfg&c){ifstream in(c.stream);string s((istreambuf_iterator<char>(in)),{});vector<uint8_t>v;for(char x:s){if(x>='1'&&x<='9')v.push_back(x-'0');else if(x=='T')v.push_back(10);else if(x=='A')v.push_back(1);}
 // Honour arm= before the table is built, then build it through setupTable so that a supplied
 // polfile= is loaded exactly as it is in every other mode. Both used to be skipped here.
 Cfg cc=c;if(!cc.arm.empty())applyArm(cc);
 Table tb;setupTable(tb,cc);tb.sh.file=&v;tb.log=true;Round q;printf("[");for(int i=0;i<cc.rounds;i++){tb.round(q);printf("%s",i?",\n":"");pr(q,cc.boxes,cc.ledger);}printf("]\n");}


// ==========================================================================
// Stage 04B experiment modes. Ported from the scratch engine used to produce
// the Stage 04B report so that the study can be re-run with this engine.
// They add new modes and new output only; the pre-existing modes above are
// untouched.
// ==========================================================================


// Build a table whose strategy comes from the built-in American chart, from a policy file
// when one is supplied, and then from any single-cell overrides. A supplied policy file
// always overrides the built-in chart, so every arm can be played under any policy.
//
// mode=replay builds its table through this function as well. It used to call st.init(c)
// directly, which silently ignored polfile=: a replay asked to play a supplied policy table
// answered with the built-in American chart instead, and gave no indication that the file
// had been passed over. Found on 2026-12-25 while cross-checking the playing assistant
// against the engine under the ENHC rule, where two states out of 540 disagreed.
static void setupTable(Table&tb,const Cfg&c){
 tb.c=c;tb.st.init(c);
 if(!c.polfile.empty())tb.st.loadPolicy(c.polfile);
 else if(c.policy==1||c.policy==2){fprintf(stderr,"arm %s needs polfile\n",c.arm.c_str());exit(2);}
 tb.st.applyOverrides(c.ov);}

// Play one shoe from an already materialized deck and accumulate into a.
static void play_shoe(Table&tb,Round&q,Acc&a){
 const Cfg&c=tb.c;
 do{int p0=tb.sh.pos;tb.round(q);a.cards+=tb.sh.pos-p0;a.n++;double p=0;
   for(int b=0;b<c.boxes;b++){double u=q.net[b];a.s[b]+=u;a.ss[b]+=u*u;p+=u;}
   if(c.boxes==2)a.xy+=q.net[0]*q.net[1];
   double u=q.net[0];int h=(int)lround(u*(c.bj==1.5?2:10));if(c.bj==1.5){a.hist[h+40]++;a.cathist[q.cat[0]][h+40]++;a.pairh[(int)lround(p*2)+80]++;}
   a.cat[q.cat[0]]++;a.catsum[q.cat[0]]+=u;a.dbj+=q.dbj;a.dbl+=q.doubles;a.spl+=q.splits;a.sur+=q.sur[0];
   a.tot_rounds+=c.boxes;a.tot_net+=p;a.led_init+=c.boxes;
   for(int b=0;b<c.boxes;b++){a.led_split+=q.led_split[b];a.led_dbl+=q.led_dbl[b];a.led_ret+=q.led_ret[b];a.led_loss+=q.led_loss[b];
    if(q.dbj){a.dbj_rounds++;if(q.led_ret[b]>0)a.dbj_loss_extra+=q.led_ret[b];}
    if(q.dbj_has[b]){double we=q.dbj_W[b]-1.0;double be=q.dbj_obo[b]-1.0;
     a.dbj_wager_excess+=we;a.dbj_wager_excess_sq+=we*we;a.dbj_obo_excess+=be;a.dbj_obo_excess_sq+=be*be;}}
  }while(c.csm?(false):(tb.sh.left()>c.cut));
 if(tb.sh.dry){fprintf(stderr,"shoe ran dry\n");exit(3);}}

// batches mode: per-batch totals for one arm, so whole batches can be resampled outside.
static void runbatches(const Cfg&c){int T=c.threads,K=c.batches;vector<Acc>A(K);vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){Table tb;setupTable(tb,c);tb.sh.init(c.decks);Rng r;u64 z=c.seed*1000003ULL+k;r.seed(z);tb.sh.r=&r;Round q;Acc a;
   u64 S=c.shoes/K;for(u64 i=0;i<S;i++){tb.sh.materialize();a.shoes++;play_shoe(tb,q,a);}
   A[k]=a;}});
 for(auto&x:th)x.join();
 for(int k=0;k<K;k++)printf("{\"batch\":%d,\"shoes\":%.0f,\"rounds\":%.0f,\"original_stakes\":%.0f,\"net\":%.6f,\"led_split\":%.0f,\"led_dbl\":%.0f,\"led_returned\":%.0f,\"led_loss\":%.6f,\"dbj_box_rounds\":%.0f}\n",k,A[k].shoes,A[k].n,A[k].tot_rounds,A[k].tot_net,A[k].led_split,A[k].led_dbl,A[k].led_ret,A[k].led_loss,A[k].dbj_rounds);}

// Replay record with the per-box ledger, in the layout used by mode=diverge.
static void prx(const Round&r,int B){
 printf("{\"cards\":[");for(size_t i=0;i<r.cards.size();i++)printf("%s%d",i?",":"",r.cards[i]);
 printf("],\"events\":[");for(size_t i=0;i<r.ev.size();i++)printf("%s{\"total\":%d,\"soft\":%s,\"up\":%d,\"after_split\":%s,\"action\":\"%c\"}",i?",":"",r.ev[i].val,r.ev[i].soft=='s'?"true":"false",r.ev[i].up,r.ev[i].split?"true":"false",r.ev[i].act);
 printf("],\"ledger\":[");for(int b=0;b<B;b++)printf("%s{\"initial\":%.0f,\"split_stakes\":%.0f,\"double_stakes\":%.0f,\"returned\":%.0f,\"finalized_losses\":%g,\"net\":%g,\"hands\":%d}",b?",":"",r.led_init[b],r.led_split[b],r.led_dbl[b],r.led_ret[b],r.led_loss[b],r.net[b],r.led_hands[b]);
 printf("],\"net\":[%g",r.net[0]);if(B==2)printf(",%g",r.net[1]);printf("],\"dealer_bj\":%s}",r.dbj?"true":"false");}

// paired mode. For each batch k and shoe i one deck is materialized from the shared
// generator and an identical copy is handed to every arm, so the comparison is aligned
// at the shoe boundary even when arms consume different numbers of cards.
// The policy file belongs to the ARM, not to the position in the argument list: arm C uses
// polC, arm D uses polD, every other arm uses the built-in American chart.
static string policy_for_arm(const Cfg&c0,const string&name){
 if(name=="C")return c0.polA;
 if(name=="D")return c0.polB;
 return "";}
static void runpaired(const Cfg&c0){
 vector<string>names;stringstream ss(c0.arms);string t;while(getline(ss,t,','))if(!t.empty())names.push_back(t);
 int A=(int)names.size();if(A<2){fprintf(stderr,"paired mode needs arms=A,B,...\n");exit(2);}
 vector<Cfg>cs(A);
 for(int a=0;a<A;a++){cs[a]=c0;cs[a].arm=names[a];cs[a].polfile=policy_for_arm(c0,names[a]);applyArm(cs[a]);}
 int T=c0.threads,K=c0.batches;vector<vector<Acc>>R(A,vector<Acc>(K));vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){
   Rng r;u64 z=c0.seed*1000003ULL+k;r.seed(z);
   vector<Table>tbs(A);for(int a=0;a<A;a++){setupTable(tbs[a],cs[a]);tbs[a].sh.init(c0.decks);tbs[a].sh.lazy=false;}
   Round q;
   u64 S=c0.shoes/K;
   for(u64 i=0;i<S;i++){
    // Materialize the deck once from the shared generator, then copy it to every arm.
    vector<uint8_t>deck;{Shoe tmp;tmp.init(c0.decks);tmp.r=&r;tmp.materialize();deck=tmp.c;}
    for(int a=0;a<A;a++){tbs[a].sh.c=deck;tbs[a].sh.n=(int)deck.size();tbs[a].sh.pos=0;tbs[a].sh.dry=false;
     Rng dummy;tbs[a].sh.r=&dummy;Acc acc;play_shoe(tbs[a],q,acc);acc.shoes=1;R[a][k].add(acc);}
   }}});
 for(auto&x:th)x.join();
 for(int a=0;a<A;a++){Acc G;for(auto&x:R[a])G.add(x);
  printf("{\"kind\":\"arm\",\"arm\":\"%s\",\"policy_file\":\"%s\",\"timing\":%d,\"peek\":%d,\"obo\":%d,\"settle\":%d,\"policy\":%d,\"decks\":%d,\"boxes\":%d,\"cut_cards\":%d,\"seed\":%llu,\"batches\":%d,",cs[a].arm.c_str(),cs[a].polfile.c_str(),cs[a].timing,cs[a].peek,cs[a].obo,cs[a].settle,cs[a].policy,cs[a].decks,cs[a].boxes,cs[a].cut,(unsigned long long)cs[a].seed,K);
  printf("\"shoes\":%.0f,\"rounds\":%.0f,\"original_stakes\":%.0f,\"tot_net\":%.6f,\"ev_per_stake_pct\":%.8f,\"led_init\":%.0f,\"led_split\":%.0f,\"led_dbl\":%.0f,\"led_returned\":%.0f,\"led_loss\":%.6f,\"dealer_bj_box_rounds\":%.0f,",G.shoes,G.n,G.tot_rounds,G.tot_net,100*G.tot_net/G.tot_rounds,G.led_init,G.led_split,G.led_dbl,G.led_ret,G.led_loss,G.dbj_rounds);
  double N=G.tot_rounds;
  printf("\"dbj_wager_excess_per_stake_pp\":%.8f,\"dbj_wager_excess_se_pp\":%.8f,\"dbj_obo_excess_per_stake_pp\":%.8f,\"dbj_obo_excess_se_pp\":%.8f}\n",
  100*G.dbj_wager_excess/N,100*sqrt((G.dbj_wager_excess_sq/N-pow(G.dbj_wager_excess/N,2))/N),
  100*G.dbj_obo_excess/N,100*sqrt((G.dbj_obo_excess_sq/N-pow(G.dbj_obo_excess/N,2))/N));}
 for(int k=0;k<K;k++){printf("{\"kind\":\"batch\",\"batch\":%d",k);
  for(int a=0;a<A;a++)printf(",\"%s_rounds\":%.0f,\"%s_stakes\":%.0f,\"%s_net\":%.6f,\"%s_split\":%.0f,\"%s_dbl\":%.0f,\"%s_ret\":%.0f,\"%s_loss\":%.6f",names[a].c_str(),R[a][k].n,names[a].c_str(),R[a][k].tot_rounds,names[a].c_str(),R[a][k].tot_net,names[a].c_str(),R[a][k].led_split,names[a].c_str(),R[a][k].led_dbl,names[a].c_str(),R[a][k].led_ret,names[a].c_str(),R[a][k].led_loss);
  printf("}\n");}}

// diverge mode: two arms on identical materialized shoes, reporting the first round at
// which the decisions or the settlement differ, with both round logs.
static bool same_events(const Round&x,const Round&y){
 if(x.ev.size()!=y.ev.size())return false;
 for(size_t i=0;i<x.ev.size();i++){const Ev&p=x.ev[i],&q=y.ev[i];if(p.val!=q.val||p.soft!=q.soft||p.up!=q.up||p.act!=q.act||p.split!=q.split)return false;}
 return true;}
static void rundiverge(const Cfg&c0){
 Cfg ca=c0,cb=c0;ca.arm=c0.ovA;cb.arm=c0.ovB;
 // The policy file belongs to the arm, exactly as in paired mode.
 ca.polfile=policy_for_arm(c0,c0.ovA);cb.polfile=policy_for_arm(c0,c0.ovB);
 applyArm(ca);applyArm(cb);
 ca.boxes=cb.boxes=c0.boxes;ca.enhc=(ca.timing==1);cb.enhc=(cb.timing==1);
 Table ta,tb;setupTable(ta,ca);setupTable(tb,cb);ta.log=tb.log=true;ta.sh.init(c0.decks);tb.sh.init(c0.decks);
 Rng r;r.seed(c0.seed);ta.sh.lazy=tb.sh.lazy=false;
 Round qa,qb;u64 rounds_done=0;int found=0;
 for(u64 s=0;s<c0.shoes&&!found;s++){
  Shoe tmp;tmp.init(c0.decks);tmp.r=&r;tmp.materialize();ta.sh.c=tmp.c;tb.sh.c=tmp.c;ta.sh.n=tb.sh.n=(int)tmp.c.size();ta.sh.pos=tb.sh.pos=0;ta.sh.dry=tb.sh.dry=false;
  do{int pa0=ta.sh.pos,pb0=tb.sh.pos;ta.round(qa);tb.round(qb);rounds_done++;
   bool dec=!same_events(qa,qb);bool netdiff=false;for(int b=0;b<c0.boxes;b++)if(fabs(qa.net[b]-qb.net[b])>1e-9)netdiff=true;
   if(dec||netdiff){found=1;
    printf("{\"shoe_index\":%llu,\"round_in_shoe\":%llu,\"rounds_before_difference\":%llu,\"arm1\":\"%s\",\"arm2\":\"%s\",\"decision_difference\":%s,\"settlement_difference\":%s,\"cards_from_position\":%d", (unsigned long long)s,(unsigned long long)0,(unsigned long long)(rounds_done-1),ca.arm.c_str(),cb.arm.c_str(),dec?"true":"false",netdiff?"true":"false",pa0);
    printf(",\"position_aligned_at_this_round\":%s,\"arm1_start_position\":%d,\"arm2_start_position\":%d,\"dealer_bj1\":%s,\"dealer_bj2\":%s,\"identical_cards_drawn\":%s,\"arm1_log\":",pa0==pb0?"true":"false",pa0,pb0,qa.dbj?"true":"false",qb.dbj?"true":"false",(qa.cards==qb.cards)?"true":"false");prx(qa,c0.boxes);printf(",\"arm2_log\":");prx(qb,c0.boxes);printf("}\n");break;}
  }while(ta.sh.left()>c0.cut&&tb.sh.left()>c0.cut);}
 if(!found)printf("{\"rounds_before_difference\":%llu,\"first_difference\":null,\"arm1\":\"%s\",\"arm2\":\"%s\"}\n",(unsigned long long)rounds_done,ca.arm.c_str(),cb.arm.c_str());}

// cellev mode. For every round whose first decision matches the requested cell, the round
// is replayed from the identical shoe position twice, once forcing each of the two
// actions. The paired difference of the two outcomes measures the value of the deviation.
// cellk: 1 hard total, 2 soft total, 3 pair of value. cellu: dealer upcard, 10 or A.
static void runcellev(const Cfg&c0){
 Cfg c=c0;if(!c.arm.empty())applyArm(c);
 Table base;setupTable(base,c);base.sh.init(c.decks);Rng r;r.seed(c.seed);base.sh.r=&r;base.sh.lazy=false;
 double n=0,sa=0,sb=0,saa=0,sbb=0,sab=0;
 for(u64 i=0;i<c.shoes;i++){
  base.sh.materialize();
  for(;;){
   if(base.sh.left()<=c.cut)break;
   int p0=base.sh.pos;
   base.sh.pos=p0;
   Table tl=base;tl.log=true;Round ql;tl.force_on=false;tl.forced_used=false;tl.sh.r=&r;
   tl.round(ql);
   base.sh.pos=tl.sh.pos;
   bool hit=false;
   if(!ql.ev.empty()){const Ev&e=ql.ev[0];
    int kk;int vv;
    if(e.pair>0){kk=3;vv=e.pair;} else if(e.soft=='s'){kk=2;vv=e.val;} else {kk=1;vv=e.val;}
    if(kk==c.cell_kind&&vv==c.cell_val&&e.up==c.cell_up)hit=true;}
   if(hit){
    Round ra,rb;
    Table ta=base;ta.sh.pos=p0;ta.log=false;ta.R=&ra;ta.force_on=true;ta.f_kind=c.cell_kind;ta.f_val=c.cell_val;ta.f_up=c.cell_up;ta.f_act=c.cell_a1;ta.forced_used=false;ta.sh.r=&r;ta.round(ra);
    Table tb=base;tb.sh.pos=p0;tb.log=false;tb.R=&rb;tb.force_on=true;tb.f_kind=c.cell_kind;tb.f_val=c.cell_val;tb.f_up=c.cell_up;tb.f_act=c.cell_a2;tb.forced_used=false;tb.sh.r=&r;tb.round(rb);
    double xa=ra.net[0],xb=rb.net[0];
    n++;sa+=xa;sb+=xb;saa+=xa*xa;sbb+=xb*xb;sab+=xa*xb;}
  }}
 double ma=n?sa/n:0,mb=n?sb/n:0;
 double va=n?saa/n-ma*ma:0,vb=n?sbb/n-mb*mb:0,cab=n?sab/n-ma*mb:0;
 double vd=va+vb-2*cab;double se=(n>1&&vd>0)?sqrt(vd/n):0;
 printf("{\"kind\":\"cellev\",\"arm\":\"%s\",\"boxes\":%d,\"settle\":%d,\"cell\":{\"kind\":%d,\"value\":%d,\"up\":%d,\"a1\":\"%c\",\"a2\":\"%c\"},\"seed\":%llu,\"occurrences\":%.0f,\"ev_a1\":%.6f,\"ev_a2\":%.6f,\"diff_a1_minus_a2\":%.6f,\"se\":%.6f,\"t\":%.4f}\n",c.arm.c_str(),c.boxes,c.settle,c.cell_kind,c.cell_val,c.cell_up,c.cell_a1,c.cell_a2,(unsigned long long)c.seed,n,ma,mb,ma-mb,se,se>0?(ma-mb)/se:0);}

// cutdiag mode: shoe consumption and cut-card accounting for one arm.
static void runcutdiag(const Cfg&c0){Cfg c=c0;if(!c.arm.empty())applyArm(c);Table tb;setupTable(tb,c);tb.sh.init(c.decks);Rng r;r.seed(c.seed);tb.sh.r=&r;Round q;
 double shoes=0,rounds=0,cards=0;
 for(u64 i=0;i<c.shoes;i++){tb.sh.materialize();shoes++;
  do{int p0=tb.sh.pos;tb.round(q);int used=tb.sh.pos-p0;rounds++;cards+=used;}while(tb.sh.left()>c.cut);}
 double n=rounds/shoes;
 printf("{\"arm\":\"%s\",\"boxes\":%d,\"cut_cards\":%d,\"decks\":%d,\"seed\":%llu,\"shoes\":%.0f,\"rounds\":%.0f,\"rounds_per_shoe\":%.6f,\"cards_per_round\":%.6f,\"cards_used_per_shoe\":%.4f,\"cut_fraction_of_shoe\":%.6f}\n",c.arm.c_str(),c.boxes,c.cut,c.decks,(unsigned long long)c.seed,shoes,rounds,n,cards/rounds,cards/shoes,c.cut/(double)(c.decks*52));}

int main(int n,char**a){Cfg c;for(int i=1;i<n;i++){string s=a[i];size_t e=s.find('=');string k=s.substr(0,e),v=s.substr(e+1);
  if(k=="decks")c.decks=stoi(v);else if(k=="h17")c.h17=stoi(v);else if(k=="das")c.das=stoi(v);else if(k=="ls")c.ls=stoi(v);else if(k=="rsa")c.rsa=stoi(v);else if(k=="hsa")c.hsa=stoi(v);else if(k=="maxh")c.maxh=stoi(v);else if(k=="boxes")c.boxes=stoi(v);else if(k=="cut")c.cut=stoi(v);else if(k=="enhc")c.enhc=stoi(v);else if(k=="timing"){c.timing=stoi(v);c.s4b_explicit=true;}else if(k=="peek"){c.peek=stoi(v);c.s4b_explicit=true;}else if(k=="settle"){c.settle=stoi(v);c.s4b_explicit=true;c.settle_override=1;}else if(k=="arm"){c.arm=v;c.s4b_explicit=true;applyArm(c);}else if(k=="ledger")c.ledger=stoi(v);
  else if(k=="arms")c.arms=v;else if(k=="polfile")c.polfile=v;else if(k=="polC")c.polA=v;else if(k=="polD")c.polB=v;
  else if(k=="divA")c.ovA=v;else if(k=="divB")c.ovB=v;else if(k=="obo")c.obo=stoi(v);else if(k=="bb")c.bb=stoi(v);
  else if(k=="settle_override")c.settle_override=stoi(v);
  else if(k=="cellk")c.cell_kind=stoi(v);else if(k=="cellv")c.cell_val=stoi(v);else if(k=="cellu")c.cell_up=(v=="A"?1:stoi(v));else if(k=="cella1")c.cell_a1=v[0];else if(k=="cella2")c.cell_a2=v[0];else if(k=="csm")c.csm=stoi(v);else if(k=="split")c.splitboth=v=="both";else if(k=="dealerall")c.dealerall=stoi(v);else if(k=="bj")c.bj=stod(v);else if(k=="seed")c.seed=stoull(v);else if(k=="shoes")c.shoes=(u64)stod(v);else if(k=="threads")c.threads=stoi(v);else if(k=="batches")c.batches=stoi(v);else if(k=="ov")c.ov=v;else if(k=="mode")c.mode=v;else if(k=="out")c.out=v;else if(k=="stream")c.stream=v;else if(k=="rounds")c.rounds=stoi(v);else{fprintf(stderr,"unknown %s\n",k.c_str());return 2;}}
 // Stage 04B backward compatibility. enhc=1 predates the timing/peek/settle knobs and
 // meant exactly "no hole card, every wager exposed on a dealer blackjack", which is
 // timing=1, peek=0, settle=0. Honour it so that historical rows produced with enhc=1,
 // such as the ENHC row in docs/reports/blackjack_rules.md, stay reproducible.
 // An explicit arm/timing/peek/settle always wins over the legacy flag.
 if(!c.s4b_explicit&&c.enhc){c.timing=1;c.peek=0;c.settle=0;}
 if(c.mode=="stats")runstats(c);
 else if(c.mode=="count")runcount(c);
 else if(c.mode=="path")runpath(c);
 else if(c.mode=="replay")runreplay(c);
 else if(c.mode=="batches"){if(!c.arm.empty())applyArm(c);runbatches(c);}
 else if(c.mode=="paired")runpaired(c);
 else if(c.mode=="diverge")rundiverge(c);
 else if(c.mode=="cellev")runcellev(c);
 else if(c.mode=="cutdiag")runcutdiag(c);
 else{fprintf(stderr,"unknown mode %s\n",c.mode.c_str());return 2;}
 return 0;}
