// s04b_engine: Stage 04B simulator for isolating six-deck blackjack rule effects
// (dealer-card timing, peek information, settlement of additional wagers,
// policy adaptation). Scratch-copy extension of the pinned baseline engine
// code/b22/b22_engine.cpp (commit c9ba1a07c91cb6551c2f18a449c390ac56fc93b0).
//
// Build: g++ -O3 -march=native -std=c++17 -pthread s04b_engine.cpp -o s04b_engine
// All arguments are key=value. Modes:
//   stats    one arm, jackknife over batches of shoes            -> one JSON line
//   batches  one arm, per-batch totals                           -> one JSON line per batch
//   replay   deterministic card stream, per-round log + ledger   -> JSON array
//   paired   several arms on the SAME materialized shoes          -> JSON per arm + pairing block
//   diverge  two arms on the SAME materialized shoes, logs the first round in
//            which decisions or settlement differ                  -> JSON
//   cutdiag  shoe consumption / cut-card diagnostics for one arm -> JSON
//
// Card codes: 1=ace, 2..9, 10=ten-valued. Money unit: one original bet on one box.
// Original stake = 1 per box; every split adds one stake per new hand; a double adds 1.
//
// Arms (Stage_04B_ENHC_Prompt.md). Columns: timing / peek / settlement on dealer BJ / policy
//   A  hole card, dealt with the initial cards; dealer peeks; BJ ends the round before
//      any player action (original stake lost, player natural pushes)     American chart
//   H  hole card dealt with the initial cards; no peek; players act; on dealer BJ all
//      exposed wagers (double/split stakes included) are lost              American chart
//   B  dealer's second card only after all player actions; on dealer BJ all exposed
//      wagers are lost (ENHC timing + all-exposed settlement)              American chart
//   C  as B, but the independently derived ENHC policy                     derived ENHC chart
//   E  as B, but strict original-bet-only settlement (OBO): on dealer BJ the original
//      stake (1) is lost, double and split stakes are returned              American chart
//   D  as E, but the independently derived OBO policy                       derived OBO chart
// Settlement modes (settle=), used when the dealer's first two cards make blackjack.
// A hand that busted BEFORE the dealer blackjack keeps its loss under EVERY arm and
// every settlement mode (declared explicitly; see report). A doubled hand can never
// bust under this rule set, so a "busted double" does not exist here.
//   settle=0 "all"  (ENHC, arms H/B/C): every exposed wager is lost, including double
//                   and split stakes.                                WoO rule-variations note 7
//   settle=1 "obo"  (strict OBO, arms E/D): exactly one original stake per BOX is
//                   lost; all double and split stakes returned.     WoO Australian BJ, "OBO"
//   settle=2 "obbo" (original-and-busted-bets-only): each LIVE hand loses one unit
//                   (its own original bet; split children each have one), double
//                   stakes returned; busted hands keep their loss.  WoO Australian BJ, "OBBO"
//   settle=3 "bb1"  (busted bets plus one): busted hands keep their loss and exactly
//                   one unit is taken from the live wagers; the rest is returned.
//                                                                   WoO Australian BJ, "BB+1"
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

// hsa=0 (pinned protocol): split aces receive exactly one card and the hand is finished
// (no hit, no double, no further decision). hsa=1: player may draw to split aces.
struct Cfg{int decks=6,h17=0,das=1,ls=0,es=0,rsa=0,hsa=0,maxh=4,boxes=2,cut=78,enhc=0,csm=0,splitboth=0,dealerall=0;
 int timing=0,peek=1,obo=0,policy=0,bb=0,settle=0,settle_override=0;double bj=1.5;
 u64 seed=1,shoes=100000;int threads=2,batches=100;string arm="",arms="",polfile="",polA="",polB="",mode="stats",out="",stream="",ovA="",ovB="";int rounds=0,do_ov=0;string ov="";
 int cell_kind=0,cell_val=0,cell_up=0;char cell_a1='S',cell_a2='H';};

// Strategy tables. Codes per b22: H S D d P p R r Q.
struct Strat{char hard[22][11],soft[22][11],pair[11][11];
 static void row(char*dst,const char*s){for(int i=0;i<9;i++)dst[i+2]=s[i];dst[1]=s[9];}
 void init(const Cfg&c){memset(this,'S',sizeof *this);
  for(int t=4;t<=8;t++)row(hard[t],"HHHHHHHHHH");
  row(hard[9],"HDDDDHHHHH");row(hard[10],"DDDDDDDDHH");row(hard[11],c.h17?"DDDDDDDDDD":"DDDDDDDDDH");
  row(hard[12],"HHSSSHHHHH");row(hard[13],"SSSSSHHHHH");row(hard[14],"SSSSSHHHHH");
  row(hard[15],c.h17?"SSSSSHHHRR":"SSSSSHHHRH");row(hard[16],"SSSSSHHRRR");
  for(int t=17;t<=21;t++)row(hard[t],"SSSSSSSSSS"); if(c.h17)row(hard[17],"SSSSSSSSSr");
  row(soft[12],"HHHHHHHHHH");
  row(soft[13],"HHHDDHHHHH");row(soft[14],"HHHDDHHHHH");row(soft[15],"HHDDDHHHHH");row(soft[16],"HHDDDHHHHH");
  row(soft[17],"HDDDDHHHHH");row(soft[18],c.h17?"dddddSSHHH":"SddddSSHHH");
  row(soft[19],c.h17?"SSSSdSSSSS":"SSSSSSSSSS");row(soft[20],"SSSSSSSSSS");row(soft[21],"SSSSSSSSSS");
  for(int k=1;k<=10;k++)row(pair[k],"----------");
  row(pair[2],"ppPPPPHHHH");row(pair[3],"ppPPPPHHHH");row(pair[4],"HHHppHHHHH");row(pair[6],"pPPPPHHHHH");
  row(pair[7],"PPPPPPHHHH");row(pair[8],c.h17?"PPPPPPPPPQ":"PPPPPPPPPP");row(pair[9],"PPPPPSPPSS");row(pair[1],"PPPPPPPPPP");}
 // Load a policy table from JSON: {"hard":[...22 strings len 11],"soft":[...],"pair":[...11 strings len 11]}
 // Index = dealer upcard (1 = ace, 2..9, 10 = ten). Codes as above; '-' means "no pair row".
 void loadPolicy(const string&path);
 // Single-cell overrides, e.g. "H11v10:H,S18vA:D,P8v10:H" (applied after any policy file).
 // Codes: H/S/D as usual, P split, '-' clears a pair row so the hard total is used.
 void applyOverrides(const string&ov);
};

void Strat::loadPolicy(const string&path){
 ifstream f(path); if(!f){fprintf(stderr,"cannot open policy %s\n",path.c_str());exit(2);}
 string s((istreambuf_iterator<char>(f)),istreambuf_iterator<char>());
 auto grab=[&](const char*key)->vector<string>{
  string ks=string("\"")+key+"\""; size_t a=s.find(ks); if(a==string::npos){fprintf(stderr,"missing %s\n",key);exit(2);}
  // skip whitespace, ':' and whitespace to reach the '['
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
 for(int k=1;k<=10;k++){if(P[k].size()<11){fprintf(stderr,"policy %s: short pair row %d\n",path.c_str(),k);exit(2);}for(int u=1;u<=10;u++)pair[k][u]=P[k][u];}
}

// A materialized shoe: the exact card sequence, fixed before any arm plays it.
// Arms that consume different numbers of cards walk the same vector, so the
// decks observed in round r are identical up to the first action that differs.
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

struct Shoe{vector<uint8_t>c;int pos=0,n=0;Rng*r=nullptr;const vector<uint8_t>*file=nullptr;size_t fp=0,stride=1;bool lazy=true;bool dry=false;
 void init(int decks){c.clear();for(int d=0;d<decks;d++)for(int s=0;s<4;s++){for(int k=1;k<=9;k++)c.push_back(k);for(int j=0;j<4;j++)c.push_back(10);}n=c.size();pos=0;}
 void shuffle(){pos=0;}
 // Full Fisher-Yates shuffle of the whole vector from the generator (used to
 // materialize a shoe exactly once; every arm then reads the same sequence).
 void materialize(){for(int i=n-1;i>0;i--){int j=(int)r->below((uint32_t)(i+1));swap(c[i],c[j]);}pos=0;}
 int draw(){if(file){int v=(*file)[fp];fp+=stride;if(fp>=file->size()){stride++;fp-=file->size();}return v;}
  if(pos>=n){dry=true;return 10;}
  if(lazy){int j=pos+r->below(n-pos);swap(c[pos],c[j]);}return c[pos++];}
 int left()const{return n-pos;}};

struct Hand{int low=0,ace=0,n=0,first=0;bool split=false,dbl=false,sur=false,ace_one=false;
 void add(int k){low+=k;ace|=k==1;if(!n)first=k;n++;}int soft()const{return ace&&low<=11;}int val()const{return soft()?low+10:low;}
 bool natural()const{return n==2&&ace&&low==11;}};

struct Ev{int up,val;char soft,act;bool split;int hand;int pair;};
struct Round{double net[2];int cat[2];bool dbj;vector<int>cards;vector<Ev>ev;int doubles=0,splits=0;bool sur[2];
 // per-box ledger: initial stake (=1), extra split stakes, double stakes, returned stakes, net,
 // and finalized losses (sum of positive losses over hands, incl. dealer-BJ settlement)
 double init[2],splits_x[2],dbl_x[2],returned[2],loss[2];int hands_n[2];
 // dealer-blackjack decomposition inputs for the box (zero unless dbj and no player natural)
 double dbj_W[2],dbj_B[2],dbj_obo[2];bool dbj_has[2];};

struct Table{Cfg c;Strat st;Shoe sh;bool log=false;Round*R=nullptr;
 int up=0,hole=0;
 bool force_on=false;int f_kind=0,f_val=0,f_up=0;char f_act=0;bool forced_used=false;
 int draw(){int k=sh.draw();if(log)R->cards.push_back(k);return k;}
 void note(const Hand&h,char a){if(log)R->ev.push_back({up,h.val(),(char)(h.soft()?'s':'h'),a,h.split,0,(h.n==2&&h.low==2*h.first)?h.first:0});}
 void play(vector<Hand>&hs,size_t i,int box,bool first){
  for(;;){Hand&h=hs[i];int v=h.val();
   if(v>=21)return;
   bool pair=h.n==2&&h.low==2*h.first; bool two=h.n==2; bool aces=h.first==1;
   bool cansplit=pair&&(int)hs.size()<c.maxh&&!(aces&&h.split&&!c.rsa);
   // split-ace child: its second card was already dealt at split time; with hsa=0 the
   // hand is finished at once (no decision, no further card). Resplit would still be
   // possible only with rsa=1, which is checked below.
   if(h.split&&aces&&!c.hsa&&!(cansplit))return;
   bool candbl=two&&(!h.split||c.das)&&!h.ace_one;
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
     // a forced split is only legal when a split is allowed by the table rules
     if(!(f_act=='P'&&!cansplit)){a=f_act;forced_used=true;}}}
   if(first){R->cat[box]=a=='D'?1:a=='P'?2:0;first=false;}
   note(h,a);
   if(a=='S')return;
   if(a=='R'){h.sur=true;R->sur[box]=true;return;}
   if(a=='H'){h.add(draw());continue;}
   if(a=='D'){h.dbl=true;R->doubles++;h.add(draw());return;}
   R->splits++;int k=h.first;Hand x;x.add(k);x.split=true;Hand y=x;
   if(c.splitboth){x.add(draw());y.add(draw());hs[i]=x;hs.push_back(y);size_t j=hs.size()-1;play(hs,i,box,false);play(hs,j,box,false);}
   else{x.add(draw());hs[i]=x;hs.push_back(y);size_t j=hs.size()-1;play(hs,i,box,false);hs[j].add(draw());play(hs,j,box,false);}
   return;}}
 // Settlement of one box. Fills net and the ledger fields. See header for modes.
 // A hand that busts keeps its loss; that is settled when it busts and is never undone
 // by a later dealer blackjack.
 // On a dealer blackjack the box-level settlement is (W = all wagers on the box,
 // B = wagers of busted hands, L = number of live hands, V = wagers of live hands):
 //   settle=0 all-exposed (ENHC)  loss = W                  returned = 0
 //   settle=1 strict OBO          loss = max(B, 1)         returned = W - loss
 //   settle=2 OBBO                loss = B + L             returned = W - loss
 //   settle=3 BB+1                loss = B + (L>0 ? 1 : 0) returned = W - loss
 // The strict-OBO line follows the worked example on the Wizard of Odds Australian
 // pontoon page: bet 10, split eights to a live 18, a busted hand and a doubled 20;
 // "The remaining $30 on the table would push, because the player already lost $10 on
 // the hand that busted."  The original stake is therefore never charged twice.
 void settle_box(int b,vector<Hand>&hb,bool nat,bool dbj,int dv,Round&r){
  double u=0,returned=0,loss=0;int hands=0,dbls=0;
  if(nat){u=dbj?0:c.bj;r.hands_n[b]=0;r.net[b]=u;r.loss[b]=0;return;}
  vector<double>w(hb.size());vector<bool>bust(hb.size());
  double W=0,B=0,V=0;int L=0;
  for(size_t i=0;i<hb.size();i++){Hand&h=hb[i];w[i]=h.dbl?2:1;bust[i]=h.val()>21;hands++;if(h.dbl)dbls++;
   W+=w[i];if(h.sur)continue;if(bust[i])B+=w[i];else{V+=w[i];L++;}}
  if(!dbj){
   for(size_t i=0;i<hb.size();i++){Hand&h=hb[i];double ww=w[i];int v=h.val();
    if(h.sur){u-=0.5;loss+=0.5;}
    else if(bust[i]){u-=ww;loss+=ww;}
    else if(dv>21||v>dv)u+=ww;
    else if(v<dv){u-=ww;loss+=ww;}}
  }else{
   // surrenders are already resolved. Busted wagers sit in B in every mode; the mode
   // decides whether they are finally lost to the dealer blackjack. Strict OBO loses
   // exactly one original bet and returns everything else, busted wagers included.
   double surrenders=0;int nsur=0;for(size_t i=0;i<hb.size();i++)if(hb[i].sur){surrenders+=0.5;nsur++;}
   W-=0; // surrender wager is half a unit at risk; keep W as table wagers for the return figure
   double tbl=W-nsur*0.5;
   double tot_loss;
   if(c.settle==0)tot_loss=B+V;
   else if(c.settle==1)tot_loss=1.0;
   else if(c.settle==2)tot_loss=B+L;
   else tot_loss=B+(L>0?1.0:0.0);
   if(tot_loss>tbl)tot_loss=tbl;                       // cannot lose more than is on the table
   if(tot_loss<surrenders)tot_loss=surrenders;
   u-=tot_loss;loss+=tot_loss;surrenders+=0;returned=tbl-tot_loss;
   double obo_tot=1.0;if(obo_tot>tbl)obo_tot=tbl;if(obo_tot<surrenders)obo_tot=surrenders;
   r.dbj_W[b]=tbl;r.dbj_B[b]=B;r.dbj_obo[b]=obo_tot;r.dbj_has[b]=true;}
  r.hands_n[b]=hands;r.net[b]=u;r.dbl_x[b]+=dbls;r.splits_x[b]+=(hands-1);r.returned[b]+=returned;r.loss[b]=loss;}
 void round(Round&r){R=&r;r.doubles=r.splits=0;r.cards.clear();r.ev.clear();r.sur[0]=r.sur[1]=false;r.dbj=false;r.cat[0]=r.cat[1]=0;
  for(int b=0;b<2;b++){r.init[b]=1;r.splits_x[b]=0;r.dbl_x[b]=0;r.returned[b]=0;r.loss[b]=0;r.hands_n[b]=0;r.net[b]=0;r.dbj_W[b]=0;r.dbj_B[b]=0;r.dbj_obo[b]=0;r.dbj_has[b]=false;}
  int B=c.boxes;vector<Hand>hs[2];
  for(int b=0;b<B;b++){hs[b].reserve(8);hs[b].push_back(Hand());hs[b][0].add(draw());}
  up=draw();for(int b=0;b<B;b++)hs[b][0].add(draw());
  Hand d;d.add(up);bool dbj=false;
  if(c.timing==0){hole=draw();d.add(hole);} // hole dealt before player actions
  bool dbj_early=false;
  if(c.timing==0&&c.peek){dbj_early=d.val()==21;}
  bool nat[2]={0,0};for(int b=0;b<B;b++)nat[b]=hs[b][0].natural();
  if(!dbj_early)for(int b=0;b<B;b++)if(!nat[b])play(hs[b],0,b,true);
  if(c.timing==1){hole=draw();d.add(hole);} // dealer 2nd card after player actions (ENHC timing)
  // Dealer blackjack is a property of the dealer's first two cards, whether or not it
  // was revealed early. With a hole card dealt at the start (timing==0) the total is
  // already known, so dbj is always the true two-card 21; peek only decides whether the
  // round ended before the player acted.
  dbj=d.val()==21;
  bool live=false;for(int b=0;b<B;b++)for(auto&h:hs[b])if(!h.sur&&h.val()<=21&&!(nat[b]))live=true;
  if(c.timing==1){if(live||c.dealerall)while(d.val()<17||(d.val()==17&&d.soft()&&c.h17))d.add(draw());}
  else {if(!dbj_early&&(live||c.dealerall))while(d.val()<17||(d.val()==17&&d.soft()&&c.h17))d.add(draw());}
  r.dbj=dbj;int dv=d.val();
  for(int b=0;b<B;b++)settle_box(b,hs[b],nat[b],dbj,dv,r);
 }};

struct Acc{double n=0,s[2]={0},ss[2]={0},xy=0,shoes=0,dbj=0,dbl=0,spl=0;double hist[80]={0};double cat[3]={0},catsum[3]={0},cathist[3][80]={{0}};double pairh[160]={0};double dblwin=0,cards=0,sur=0;
 // stake-based accumulators: rounds*boxes = original stakes, net in units of original stakes
 double tot_rounds=0,tot_net=0,led_init=0,led_split=0,led_dbl=0,led_ret=0,led_loss=0,dbj_rounds=0,dbj_loss_extra=0;
 // Exact decomposition accumulators, all measured per box on dealer-blackjack rounds
 // where the player does not hold a natural:
 //   dbj_wager_excess  sum of (W - 1)          W = all wagers on the box
 //   dbj_obo_excess    sum of (obo_tot - 1). Under the corrected strict-OBO rule
 //                     obo_tot is exactly one original bet, so this sum is zero.
 // Then, in expectation per original stake,
 //   H - A = -dbj_wager_excess / stakes      (the cost of not ending the round early)
 //   E - B = (dbj_wager_excess - dbj_obo_excess) / stakes
 //   E - A = -dbj_obo_excess / stakes        (strict OBO versus the American peek rule)
 double dbj_wager_excess=0,dbj_obo_excess=0,dbj_wager_excess_sq=0,dbj_obo_excess_sq=0;
 void add(const Acc&o){n+=o.n;for(int i=0;i<2;i++){s[i]+=o.s[i];ss[i]+=o.ss[i];}xy+=o.xy;shoes+=o.shoes;dbj+=o.dbj;dbl+=o.dbl;spl+=o.spl;cards+=o.cards;sur+=o.sur;
  for(int i=0;i<80;i++)hist[i]+=o.hist[i];for(int i=0;i<160;i++)pairh[i]+=o.pairh[i];for(int k=0;k<3;k++){cat[k]+=o.cat[k];catsum[k]+=o.catsum[k];for(int i=0;i<80;i++)cathist[k][i]+=o.cathist[k][i];}
  tot_rounds+=o.tot_rounds;tot_net+=o.tot_net;led_init+=o.led_init;led_split+=o.led_split;led_dbl+=o.led_dbl;led_ret+=o.led_ret;led_loss+=o.led_loss;dbj_rounds+=o.dbj_rounds;dbj_loss_extra+=o.dbj_loss_extra;
  dbj_wager_excess+=o.dbj_wager_excess;dbj_obo_excess+=o.dbj_obo_excess;dbj_wager_excess_sq+=o.dbj_wager_excess_sq;dbj_obo_excess_sq+=o.dbj_obo_excess_sq;}};
struct Mom{double ev,var,cov;};
static Mom mom(const Acc&a,int B){double n=a.n;if(B==1){double m=a.s[0]/n;return{m,a.ss[0]/n-m*m,0};}
 double m1=a.s[0]/n,m2=a.s[1]/n;double m=(m1+m2)/2;return{m,(a.ss[0]/n-m1*m1+a.ss[1]/n-m2*m2)/2,a.xy/n-m1*m2};}

// stake-pooled EV per original stake: total net over all box-rounds / number of original stakes
static double stake_ev(const Acc&a){return a.tot_rounds>0?a.tot_net/a.tot_rounds:0;}
static Mom stake_mom(const Acc&a,int B){Mom m=mom(a,B);m.ev=stake_ev(a);return m;}

static void applyArm(Cfg&c){
 string a=c.arm;int keep_settle=c.settle;
 c.timing=0;c.peek=1;c.obo=0;c.policy=0;c.enhc=0;c.settle=0;
 if(a=="A"){c.timing=0;c.peek=1;c.settle=0;}
 else if(a=="H"){c.timing=0;c.peek=0;c.settle=0;}
 else if(a=="B"){c.timing=1;c.peek=0;c.settle=0;}
 else if(a=="C"){c.timing=1;c.peek=0;c.settle=0;c.policy=1;}
 else if(a=="E"){c.timing=1;c.peek=0;c.settle=1;}
 else if(a=="D"){c.timing=1;c.peek=0;c.settle=1;c.policy=2;}
 else {fprintf(stderr,"unknown arm %s\n",a.c_str());exit(2);}
 if(keep_settle>=0&&c.settle_override)c.settle=keep_settle;   // settle= key overrides the arm default
 c.obo=(c.settle==1);c.enhc=(c.timing==1);}

static void setupTable(Table&tb,const Cfg&c){
 tb.c=c;tb.st.init(c);
 // A supplied policy file always overrides the built-in American chart, so any arm can
 // be evaluated under any policy (crossed-policy evaluations).
 if(!c.polfile.empty())tb.st.loadPolicy(c.polfile);
 else if(c.policy==1||c.policy==2){fprintf(stderr,"arm %s needs polfile\n",c.arm.c_str());exit(2);}
 tb.st.applyOverrides(c.ov);}

// Play one shoe from a materialized deck; returns the accumulator for that shoe.
static void play_shoe(Table&tb,Round&q,Acc&a){
 const Cfg&c=tb.c;
 do{int p0=tb.sh.pos;tb.round(q);a.cards+=tb.sh.pos-p0;a.n++;double p=0;
   for(int b=0;b<c.boxes;b++){double u=q.net[b];a.s[b]+=u;a.ss[b]+=u*u;p+=u;}
   if(c.boxes==2)a.xy+=q.net[0]*q.net[1];
   double u=q.net[0];int h=(int)lround(u*(c.bj==1.5?2:10));if(c.bj==1.5){a.hist[h+40]++;a.cathist[q.cat[0]][h+40]++;a.pairh[(int)lround(p*2)+80]++;}
   a.cat[q.cat[0]]++;a.catsum[q.cat[0]]+=u;a.dbj+=q.dbj;a.dbl+=q.doubles;a.spl+=q.splits;a.sur+=q.sur[0];
   a.tot_rounds+=c.boxes;a.tot_net+=p;a.led_init+=c.boxes;
   for(int b=0;b<c.boxes;b++){a.led_split+=q.splits_x[b];a.led_dbl+=q.dbl_x[b];a.led_ret+=q.returned[b];a.led_loss+=q.loss[b];
    if(q.dbj){a.dbj_rounds++;if(q.returned[b]>0)a.dbj_loss_extra+=q.returned[b];}
    if(q.dbj_has[b]){double we=q.dbj_W[b]-1.0;double be=q.dbj_obo[b]-1.0;
     a.dbj_wager_excess+=we;a.dbj_wager_excess_sq+=we*we;a.dbj_obo_excess+=be;a.dbj_obo_excess_sq+=be*be;}}
  }while(c.csm?(false):(tb.sh.left()>c.cut));
 if(tb.sh.dry){fprintf(stderr,"shoe ran dry\n");exit(3);}}

static void runstats(const Cfg&c){int T=c.threads,K=c.batches;vector<Acc>A(K);vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){Table tb;setupTable(tb,c);tb.sh.init(c.decks);Rng r;u64 z=c.seed*1000003ULL+k;r.seed(z);tb.sh.r=&r;Round q;Acc a;
   u64 S=c.shoes/K;for(u64 i=0;i<S;i++){tb.sh.materialize();a.shoes++;play_shoe(tb,q,a);}
   A[k]=a;}});
 for(auto&x:th)x.join();Acc G;for(auto&a:A)G.add(a);Mom g=stake_mom(G,c.boxes);
 double e2=0,v2=0,c2=0;vector<Mom>J;for(int k=0;k<K;k++){Acc a;for(int j=0;j<K;j++)if(j!=k)a.add(A[j]);J.push_back(stake_mom(a,c.boxes));}
 double me=0,mv=0,mc=0;for(auto&j:J){me+=j.ev/K;mv+=j.var/K;mc+=j.cov/K;}for(auto&j:J){e2+=pow(j.ev-me,2);v2+=pow(j.var-mv,2);c2+=pow(j.cov-mc,2);}
 double f=(K-1.0)/K;
 printf("{\"arm\":\"%s\",\"decks\":%d,\"h17\":%d,\"das\":%d,\"ls\":%d,\"rsa\":%d,\"hsa\":%d,\"max_hands\":%d,\"boxes\":%d,\"cut_cards\":%d,\"timing\":%d,\"peek\":%d,\"obo\":%d,\"settle\":%d,\"policy\":%d,\"csm\":%d,\"enhc\":%d,\"bj_pays\":%g,\"seed\":%llu,\"batches\":%d,",c.arm.c_str(),c.decks,c.h17,c.das,c.ls,c.rsa,c.hsa,c.maxh,c.boxes,c.cut,c.timing,c.peek,c.obo,c.settle,c.policy,c.csm,c.enhc,c.bj,(unsigned long long)c.seed,K);
 printf("\"shoes\":%.0f,\"rounds\":%.0f,\"ev_per_box\":%.8f,\"se_ev_box\":%.8f,\"var_box\":%.8f,\"se_var\":%.8f,\"cov_boxes\":%.8f,\"se_cov\":%.8f,\"cards_per_round\":%.6f,\"doubles_per_round\":%.8f,\"splits_per_round\":%.8f,\"dealer_bj_rounds\":%.8f,\"surrender_box1\":%.8f,",G.shoes,G.n,g.ev,sqrt(f*e2),g.var,sqrt(f*v2),g.cov,sqrt(f*c2),G.cards/G.n,G.dbl/G.n,G.spl/G.n,G.dbj/G.n,G.sur/G.n);
 printf("\"original_stakes\":%.0f,\"tot_net\":%.6f,\"ev_per_stake_pct\":%.8f,\"se_ev_stake_pct\":%.8f,\"led_init\":%.0f,\"led_split\":%.0f,\"led_dbl\":%.0f,\"led_returned\":%.0f,\"led_loss\":%.6f,\"dbj_box_rounds\":%.0f,\"stakes_returned_on_dbj\":%.0f,",G.tot_rounds,G.tot_net,100*G.tot_net/G.tot_rounds,100*sqrt(f*e2),G.led_init,G.led_split,G.led_dbl,G.led_ret,G.led_loss,G.dbj_rounds,G.dbj_loss_extra);
 double N=G.tot_rounds;
 printf("\"dbj_wager_excess_per_stake_pp\":%.8f,\"dbj_wager_excess_se_pp\":%.8f,\"dbj_obo_excess_per_stake_pp\":%.8f,\"dbj_obo_excess_se_pp\":%.8f}\n",
 100*G.dbj_wager_excess/N,100*sqrt((G.dbj_wager_excess_sq/N-pow(G.dbj_wager_excess/N,2))/N),
 100*G.dbj_obo_excess/N,100*sqrt((G.dbj_obo_excess_sq/N-pow(G.dbj_obo_excess/N,2))/N));
}

static void runbatches(const Cfg&c){int T=c.threads,K=c.batches;vector<Acc>A(K);vector<thread>th;
 for(int t=0;t<T;t++)th.emplace_back([&,t]{for(int k=t;k<K;k+=T){Table tb;setupTable(tb,c);tb.sh.init(c.decks);Rng r;u64 z=c.seed*1000003ULL+k;r.seed(z);tb.sh.r=&r;Round q;Acc a;
   u64 S=c.shoes/K;for(u64 i=0;i<S;i++){tb.sh.materialize();a.shoes++;play_shoe(tb,q,a);}
   A[k]=a;}});
 for(auto&x:th)x.join();
 for(int k=0;k<K;k++)printf("{\"batch\":%d,\"shoes\":%.0f,\"rounds\":%.0f,\"original_stakes\":%.0f,\"net\":%.6f,\"led_split\":%.0f,\"led_dbl\":%.0f,\"led_returned\":%.0f,\"led_loss\":%.6f,\"dbj_box_rounds\":%.0f}\n",k,A[k].shoes,A[k].n,A[k].tot_rounds,A[k].tot_net,A[k].led_split,A[k].led_dbl,A[k].led_ret,A[k].led_loss,A[k].dbj_rounds);
}

static void pr(const Round&r,int B){
 printf("{\"cards\":[");for(size_t i=0;i<r.cards.size();i++)printf("%s%d",i?",":"",r.cards[i]);
 printf("],\"events\":[");for(size_t i=0;i<r.ev.size();i++)printf("%s{\"total\":%d,\"soft\":%s,\"up\":%d,\"after_split\":%s,\"action\":\"%c\"}",i?",":"",r.ev[i].val,r.ev[i].soft=='s'?"true":"false",r.ev[i].up,r.ev[i].split?"true":"false",r.ev[i].act);
 printf("],\"ledger\":[");for(int b=0;b<B;b++)printf("%s{\"initial\":%.0f,\"split_stakes\":%.0f,\"double_stakes\":%.0f,\"returned\":%.0f,\"finalized_losses\":%g,\"net\":%g,\"hands\":%d}",b?",":"",r.init[b],r.splits_x[b],r.dbl_x[b],r.returned[b],r.loss[b],r.net[b],r.hands_n[b]);
 printf("],\"net\":[%g",r.net[0]);if(B==2)printf(",%g",r.net[1]);printf("],\"dealer_bj\":%s}",r.dbj?"true":"false");
}
static void runreplay(const Cfg&c0){Cfg c=c0;if(!c.arm.empty())applyArm(c);ifstream in(c.stream);string s((istreambuf_iterator<char>(in)),{});vector<uint8_t>v;for(char x:s){if(x>='1'&&x<='9')v.push_back(x-'0');else if(x=='T')v.push_back(10);else if(x=='A')v.push_back(1);}
 Table tb;setupTable(tb,c);tb.c.boxes=c.boxes;tb.sh.file=&v;tb.log=true;Round q;printf("[");for(int i=0;i<c.rounds;i++){tb.round(q);printf("%s",i?",\n":"");pr(q,c.boxes);}printf("]\n");}

// ---- paired mode ---------------------------------------------------------
// For each batch k and each shoe i: materialize ONE deck (xoshiro seeded from
// c.seed, batch k), then let every arm in c.arms play that exact card sequence
// from position 0. Comparison is aligned at the shoe boundary: arm x round r in
// a shoe starts from whatever deck position arm x reached, but the underlying
// materialized card sequence is identical across arms. Per-arm, per-batch totals
// are printed so whole paired batches can be resampled.
static Cfg arm_cfg(const Cfg&base,const string&arm,const string&polfile){Cfg d=base;d.arm=arm;d.polfile=polfile;applyArm(d);return d;}
// Policy file for arm name X: C uses polC, D uses polD, everything else the American chart.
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
    // Materialise the six-deck sequence exactly once from the shared generator, then
    // hand an identical copy to every arm. Arm a plays that same sequence from card 0.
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
  printf("}\n");}
}

// ---- diverge mode --------------------------------------------------------
// Two arms on identical materialized shoes; report the first round where the
// per-box action sequences or the net results differ, with full logs.
static bool same_events(const Round&x,const Round&y){
 if(x.ev.size()!=y.ev.size())return false;
 for(size_t i=0;i<x.ev.size();i++){const Ev&p=x.ev[i],&q=y.ev[i];if(p.val!=q.val||p.soft!=q.soft||p.up!=q.up||p.act!=q.act||p.split!=q.split)return false;}
 return true;}
static string policy_for_arm(const Cfg&c0,const string&name);
static void rundiverge(const Cfg&c0){
 Cfg ca=c0,cb=c0;ca.arm=c0.ovA;cb.arm=c0.ovB;
 // The policy file belongs to the ARM, not to the position in the argument list, exactly
 // as in paired mode.  Without this, passing polC would silently turn arm B into arm C.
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
    printf(",\"position_aligned_at_this_round\":%s,\"arm1_start_position\":%d,\"arm2_start_position\":%d,\"dealer_bj1\":%s,\"dealer_bj2\":%s,\"identical_cards_drawn\":%s,\"arm1_log\":",pa0==pb0?"true":"false",pa0,pb0,qa.dbj?"true":"false",qb.dbj?"true":"false",(qa.cards==qb.cards)?"true":"false");pr(qa,c0.boxes);printf(",\"arm2_log\":");pr(qb,c0.boxes);printf("}\n");break;}
  }while(ta.sh.left()>c0.cut&&tb.sh.left()>c0.cut);}
 if(!found)printf("{\"rounds_before_difference\":%llu,\"first_difference\":null,\"arm1\":\"%s\",\"arm2\":\"%s\"}\n",(unsigned long long)rounds_done,ca.arm.c_str(),cb.arm.c_str());
}

// ---- cellev mode --------------------------------------------------------
// Conditional value of one decision cell.  For every round in a fresh sample of shoes
// whose first player decision matches the cell (kind 1 = hard total, 2 = soft total,
// 3 = pair of value; up = dealer upcard), the round is played twice from the identical
// shoe position, once forcing cell_a1 and once forcing cell_a2, under the same
// settlement rules.  The difference of the two outcomes is a paired observation of the
// value of that deviation.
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
 printf("{\"kind\":\"cellev\",\"arm\":\"%s\",\"boxes\":%d,\"settle\":%d,\"cell\":{\"kind\":%d,\"value\":%d,\"up\":%d,\"a1\":\"%c\",\"a2\":\"%c\"},\"seed\":%llu,\"occurrences\":%.0f,\"ev_a1\":%.6f,\"ev_a2\":%.6f,\"diff_a1_minus_a2\":%.6f,\"se\":%.6f,\"t\":%.4f}\n",c.arm.c_str(),c.boxes,c.settle,c.cell_kind,c.cell_val,c.cell_up,c.cell_a1,c.cell_a2,(unsigned long long)c.seed,n,ma,mb,ma-mb,se,se>0?(ma-mb)/se:0);
}

// ---- cut diagnostics -----------------------------------------------------
static void runcutdiag(const Cfg&c0){Cfg c=c0;if(!c.arm.empty())applyArm(c);Table tb;setupTable(tb,c);tb.sh.init(c.decks);Rng r;r.seed(c.seed);tb.sh.r=&r;Round q;
 double shoes=0,rounds=0,cards=0;vector<double> rounds_by_pos(c.decks*52+1,0),cards_by_pos(c.decks*52+1,0);
 for(u64 i=0;i<c.shoes;i++){tb.sh.materialize();shoes++;int rr=0;
  do{int p0=tb.sh.pos;tb.round(q);int used=tb.sh.pos-p0;rounds++;cards+=used;rr++;int p=min(p0,c.decks*52);rounds_by_pos[p]+=1;cards_by_pos[p]+=used;}while(tb.sh.left()>c.cut);}
 double n=rounds/shoes,sd=0;printf("{\"arm\":\"%s\",\"boxes\":%d,\"cut_cards\":%d,\"decks\":%d,\"seed\":%llu,\"shoes\":%.0f,\"rounds\":%.0f,\"rounds_per_shoe\":%.6f,\"cards_per_round\":%.6f,\"cards_used_per_shoe\":%.4f,\"cut_fraction_of_shoe\":%.6f}\n",c.arm.c_str(),c.boxes,c.cut,c.decks,(unsigned long long)c.seed,shoes,rounds,n,cards/rounds,cards/shoes,c.cut/(double)(c.decks*52));}

int main(int n,char**a){Cfg c;for(int i=1;i<n;i++){string s=a[i];size_t e=s.find('=');string k=s.substr(0,e),v=s.substr(e+1);
  if(k=="decks")c.decks=stoi(v);else if(k=="h17")c.h17=stoi(v);else if(k=="das")c.das=stoi(v);else if(k=="ls")c.ls=stoi(v);else if(k=="rsa")c.rsa=stoi(v);else if(k=="hsa")c.hsa=stoi(v);else if(k=="maxh")c.maxh=stoi(v);else if(k=="boxes")c.boxes=stoi(v);else if(k=="cut")c.cut=stoi(v);else if(k=="enhc")c.enhc=stoi(v);else if(k=="csm")c.csm=stoi(v);else if(k=="split")c.splitboth=v=="both";else if(k=="dealerall")c.dealerall=stoi(v);else if(k=="bj")c.bj=stod(v);else if(k=="seed")c.seed=stoull(v);else if(k=="shoes")c.shoes=(u64)stod(v);else if(k=="threads")c.threads=stoi(v);else if(k=="batches")c.batches=stoi(v);
  else if(k=="timing")c.timing=stoi(v);else if(k=="peek")c.peek=stoi(v);else if(k=="obo")c.obo=stoi(v);else if(k=="bb")c.bb=stoi(v);else if(k=="settle"){c.settle=stoi(v);c.settle_override=1;}else if(k=="policy")c.policy=stoi(v);else if(k=="arm")c.arm=v;else if(k=="arms")c.arms=v;else if(k=="polfile")c.polfile=v;else if(k=="polC")c.polA=v;else if(k=="polD")c.polB=v;else if(k=="divA")c.ovA=v;else if(k=="divB")c.ovB=v;else if(k=="ov")c.ov=v;
  else if(k=="cellk")c.cell_kind=stoi(v);else if(k=="cellv")c.cell_val=stoi(v);else if(k=="cellu")c.cell_up=(v=="A"?1:stoi(v));else if(k=="cella1")c.cell_a1=v[0];else if(k=="cella2")c.cell_a2=v[0];
  else if(k=="mode")c.mode=v;else if(k=="out")c.out=v;else if(k=="stream")c.stream=v;else if(k=="rounds")c.rounds=stoi(v);else{fprintf(stderr,"unknown %s\n",k.c_str());return 2;}}
 if(c.mode=="stats"){if(!c.arm.empty())applyArm(c);runstats(c);}
 else if(c.mode=="batches"){if(!c.arm.empty())applyArm(c);runbatches(c);}
 else if(c.mode=="replay")runreplay(c);
 else if(c.mode=="paired")runpaired(c);
 else if(c.mode=="diverge")rundiverge(c);
 else if(c.mode=="cutdiag")runcutdiag(c);
 else if(c.mode=="cellev")runcellev(c);
 else{fprintf(stderr,"unknown mode %s\n",c.mode.c_str());return 2;}return 0;}
