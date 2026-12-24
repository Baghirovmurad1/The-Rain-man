// First round, one box, peek, S17, DAS, no surrender, no RSA/HSA, 4 hands.
// Include the project's actual strategy and simulator for the reference arm.
#define main b22_original_main
#include "../../Desktop_organized_supplement/03_code/b22_engine.cpp"
#undef main
#include <array>
#include <iomanip>
#include <stdexcept>
#include <unordered_map>

namespace dp {
struct Dist {  // store only the six reachable outcomes: 17..21, 22 bust
    array<double,6> prob{};
    double& operator[](int score) {return prob[score-17];}
};
struct Limit {};
struct Cards {
    int n = 0;
    array<int,11> count{};
    bool iid = false;
    Cards(int decks) {
        iid = !decks;
        for (int k=1;k<=10;k++) {
            count[k] = (iid ? 1 : 4*decks)*(k==10 ? 4 : 1);
            n += count[k];
        }
    }
    Cards take(int rank) const {
        Cards t = *this;
        if (!iid) {
            if (!count[rank]) throw logic_error("rank exhausted");
            t.n--;
            t.count[rank]--;
        }
        return t;
    }
    // Ten-valued count <=32, all other counts <=8 (1D or 2D).
    u64 key() const {
        u64 val = count[10];
        for (int k=1;k<=9;k++) val = (val<<4) | count[k];
        return val;
    }
};

struct Total {
    int low = 0;
    bool ace = false;
    Total add(int k) const {return {low+k,ace||k==1};}
    bool soft() const {return ace && low<=11;}
    int value() const {return low+10*soft();}
    int key() const {return low*2+ace;}
};

struct EV {
    double tab = 0, opt = 0;
    char base = 'S', best = 'S';
    void add(double p, const EV& b) {tab+=p*b.tab; opt+=p*b.opt;}
    void consider(char action, const EV& b) {
        if (action==base) tab=b.tab;
        if (b.opt > opt+1e-14) {opt=b.opt; best=action;}
    }
};
Cfg rules(int decks) {
    Cfg c;
    c.decks = decks ? decks : 6;
    c.boxes = 1;
    c.das = 1;
    return c;
}

struct Solver {
    int up, forbidden;
    Strat chart;
    unordered_map<u64,Dist> dealer_cache;
    unordered_map<u64,EV> player_cache;
    map<array<int,3>,EV> queue_cache;
    size_t budget = 0;

    Solver(int decks, int u):up(u),forbidden(u==1 ? 10 : u==10 ? 1 : 0) {
        chart.init(rules(decks));
    }

    // Unseen includes the hole card. Condition on a negative peek. Marginalise
    // over all allowed hole positions BEFORE drawing each visible card.
    template<class F> void draw(const Cards& c, F f) const {
        int allowed = c.n-c.count[forbidden];
        if (!allowed || c.n<2) throw logic_error("insufficient unseen cards");
        for (int k=1;k<=10;k++) if (c.count[k]) {
            double p = c.iid ? double(c.count[k])/c.n :
                double(c.count[k])*(allowed-(k!=forbidden))/(double(c.n-1)*allowed);
            if (p>0) f(k,p,c.take(k));
        }
    }
    Dist dealer(Total h, const Cards& c, bool hole=false) {
        Dist d{};
        if (h.value()>=17) {d[min(h.value(),22)]=1;return d;}
        u64 id = (c.key()<<7) | (h.key()<<1) | hole;
        auto it = dealer_cache.find(id);
        if (it!=dealer_cache.end()) return it->second;
        if (budget && dealer_cache.size()>=budget) throw Limit{};
        int banned = hole ? forbidden : 0;
        int n = c.n-c.count[banned];
        if (n<=0) throw logic_error("dealer exhausted shoe");
        for (int k=1;k<=10;k++) if (k!=banned && c.count[k]) {
            double p=double(c.count[k])/n;
            Dist tail=dealer(h.add(k),c.take(k));
            for (int j=17;j<=22;j++) d[j]+=p*tail[j];
        }
        if (budget && dealer_cache.size()>=budget) throw Limit{};
        dealer_cache.emplace(id,d);
        return d;
    }
    double stand(int v, const Cards& c) {
        if (v>21) return -1;
        Dist d=dealer(Total{}.add(up),c,true);
        double result=d[22];
        for (int j=17;j<=21;j++) result+=d[j]*((v>j)-(v<j));
        return result;
    }
    char table(Total h, bool two) const {
        int v=h.value();
        if (v>=21) return 'S';
        char a=h.soft()?chart.soft[v][up]:chart.hard[v][up];
        if (a=='D'||a=='d') return two?'D':a=='D'?'H':'S';
        if (a=='R'||a=='r') return a=='R'?'H':'S';
        return a;
    }
    bool table_split(int a) const {
        char p=chart.pair[a][up];
        return p=='P'||p=='p'||p=='Q';
    }
    // Bellman recursion for a single hand with S/H/D, conditional on no dealer BJ.
    EV single(Total h, const Cards& c, bool two) {
        u64 id=(c.key()<<7)|(h.key()<<1)|two;
        auto it=player_cache.find(id);
        if (it!=player_cache.end()) return it->second;
        double s=stand(h.value(),c);
        EV value{s,s,table(h,two),'S'};
        if (h.value()<21) {
            EV hit;
            double dbl=0;
            draw(c,[&](int k,double p,const Cards& next) {
                Total t=h.add(k);
                hit.add(p,single(t,next,false));
                if (two) dbl+=2*p*stand(t.value(),next);
            });
            value.consider('H',hit);
            if (two) value.consider('D',{dbl,dbl});
        }
        player_cache.emplace(id,value);
        return value;
    }
    // In the iid model, already finished hands have an additive expected
    // payoff. Pending hands share the remaining split budget and original rank.
    EV queue(int rank,int pending,int remaining) {
        if (!pending) return {};
        array<int,3> id{rank,pending,remaining};
        if (queue_cache.count(id)) return queue_cache.at(id);
        EV result;
        draw(Cards(0),[&](int k,double p,const Cards& c) {
            result.add(p,hand(rank,k,c,pending-1,remaining,true));
        });
        return queue_cache[id]=result;
    }
    EV hand(int a,int b,const Cards& c,int pending=0,int remaining=3,bool split=false) {
        Total h=Total{}.add(a).add(b);
        if (!split && h.value()==21) return {1.5,1.5,'B','B'};
        if (!c.iid && (pending || split || a==b)) throw logic_error("finite split requires joint settlement");
        EV v;
        if (split && a==1) {
            double s=stand(h.value(),c);
            v={s,s};
        } else v=single(h,c,true);
        v.add(1,queue(a,pending,remaining));
        if (a==b && remaining && !(split && a==1)) {
            if (table_split(a)) v.base='P';
            v.consider('P',queue(a,pending+2,remaining-1));
        }
        return v;
    }
    EV root(int a,int b,const Cards& c) {
        double bj=double(c.count[forbidden])/c.n;
        EV v=hand(a,b,c);
        double loss=(v.base=='B'?0:bj);
        v.tab=(1-bj)*v.tab-loss;
        v.opt=(1-bj)*v.opt-loss;
        return v;
    }
};

// Replay the DP policy on a pre-dealt stream. The decision rule sees only
// visible cards and the peek result. The dealer and all split hands share a shoe.
struct Joint;
EV joint_action(Joint& j, Cards c, Total h, bool two, bool pair, int pending, int rem);
double replay(Solver& s, const vector<uint8_t>& cards, Cards unseen, bool opt, Joint* joint=nullptr) {
    int a=cards.at(0), b=cards.at(2), pos=4;
    Total dealer=Total{}.add(s.up).add(cards.at(3));
    bool natural=Total{}.add(a).add(b).value()==21;
    if (dealer.value()==21) return natural?0:-1;
    if (natural) return 1.5;
    auto draw=[&]() {
        int k=cards.at(pos++);
        unseen=unseen.take(k);
        return k;
    };
    int pending=0,remaining=3;
    vector<pair<int,int>> finished;
    bool split=false;
    for (;;) {
        Total h=Total{}.add(a).add(b);
        EV v=joint ? joint_action(*joint,unseen,h,true,a==b,pending,remaining)
                   : s.hand(a,b,unseen,pending,remaining,split);
        char action=opt?v.best:v.base;
        if (action=='P') {
            split=true;
            pending++;
            remaining--;
            b=draw();
            continue;
        }
        while (action=='H') {
            h=h.add(draw());
            if (h.value()>=21) {action='S';break;}
            EV next=joint ? joint_action(*joint,unseen,h,false,false,pending,remaining)
                          : s.single(h,unseen,false);
            action=opt?next.best:next.base;
        }
        if (action=='D') h=h.add(draw());
        finished.emplace_back(h.value(),action=='D'?2:1);
        if (!pending) break;
        pending--;
        b=draw();
    }
    while (dealer.value()<17) dealer=dealer.add(cards.at(pos++));
    double ans=0;
    for (auto [v,w]:finished)
        ans+=w*(v>21?-1:dealer.value()>21 || v>dealer.value()?1:v==dealer.value()?0:-1);
    return ans;
}

struct Stats {
    double sum=0,sq=0;
    void add(double r) {sum+=r;sq+=r*r;}
};
void experiment(int decks,int n,u64 seed) {
    vector<Solver> solvers;
    for (int u=1;u<=10;u++) solvers.emplace_back(decks,u);
    Cards full(decks);
    for (Solver& s:solvers) {
        int u=s.up;
        Cards r=full.take(u);
        for (int a=1;a<=10;a++) for (int b=a;b<=10;b++) {
            if (decks && a==b) continue;
            Cards t=r.take(a);
            double p=(a==b?1.:2.)*full.count[u]/full.n*r.count[a]/r.n*t.count[b]/t.n;
            EV v=s.root(a,b,t.take(b));
            if (v.opt<v.tab-1e-12) throw logic_error("dominated optimum");
            cout<<"root,"<<a<<','<<b<<','<<u<<','<<p<<','<<v.base<<','<<v.best<<','<<v.tab<<','<<v.opt<<'\n';
        }
        cout<<"size,"<<u<<','<<s.player_cache.size()<<','<<s.dealer_cache.size()<<'\n';
    }
    Rng rng;
    rng.seed(seed);
    Table engine;
    engine.c=rules(decks);
    engine.st.init(engine.c);
    vector<uint8_t> stream;
    if (decks) {
        engine.sh.init(decks);
        stream=engine.sh.c;
    } else stream.resize(96);
    engine.sh.file=&stream;
    Round round;
    Stats stats[3];
    for (int i=0;i<n;) {
        if (decks) {
            for (int j=int(stream.size())-1;j>0;j--) swap(stream[j],stream[rng.below(j+1)]);
            if (stream[0]==stream[2]) continue;
        } else for (auto& card:stream) card=min(10,1+int(rng.below(13)));
        engine.sh.fp=0;
        engine.sh.stride=1;
        engine.round(round);
        if (engine.sh.stride!=1) throw logic_error("short MC stream");
        double ref=round.net[0];
        Solver& s=solvers.at(stream[1]-1);
        Cards c=full.take(stream[0]).take(stream[1]).take(stream[2]);
        if (ref!=replay(s,stream,c,false)) throw logic_error("engine/replay mismatch");
        double alt=replay(s,stream,c,true);
        stats[0].add(ref);
        stats[1].add(alt);
        stats[2].add(alt-ref);
        i++;
    }
    for (auto st:stats) cout<<"mc,"<<st.sum<<','<<st.sq<<'\n';
}
// Generic finite-shoe recursion. The dealer has a single outcome shared by
// every completed hand. Encode each finished total/stake in six bits. The
// cache belongs to one original pair, one upcard and one shoe model.
struct Joint {
    Solver s;
    int rank;
    bool early=false;
    map<array<u64,3>,EV> memo;
    unordered_map<u64,EV> compact;
    size_t states() const {return early?compact.size():memo.size();}
    Joint(int decks,int up,int a,size_t limit):s(decks,up),rank(a) {s.budget=limit;}
    EV settle(const Cards& c,unsigned done) {
        double result=0;
        while (done) {
            int tag=done&63;
            result+=(1+(tag>>5))*s.stand(tag&31,c);
            done>>=6;
        }
        return {result,result};
    }
    EV next(const Cards& c,int queue,int remaining,unsigned done) {
        if (!queue) return settle(c,done);
        EV v;
        s.draw(c,[&](int k,double p,const Cards& r) {
            v.add(p,play(r,Total{}.add(rank).add(k),true,k==rank,queue-1,remaining,done));
        });
        return v;
    }
    EV play(const Cards& c,Total h,bool two,bool pair,int queue,int remaining,unsigned done) {
        array<u64,3> key{c.key(),done,u64((((h.key()*2+two)*2+pair)*4+queue)*4+remaining)};
        // 42 bits for 1D/2D composition and 13 for the active hand.
        u64 small=(key[0]<<13)|key[2];
        if (early) {
            auto it=compact.find(small);
            if (it!=compact.end()) return it->second;
        } else {
            auto it=memo.find(key);
            if (it!=memo.end()) return it->second;
        }
        if (s.budget && states()>=s.budget) throw Limit{};
        auto finish=[&](int value,bool dbl,const Cards& cards) {
            // A completed payoff can be integrated immediately. Given a
            // fixed hole, the next visible draw and any unused suffix of the
            // remaining permutation are exchangeable. The expected dealer
            // distribution is a martingale up to bounded player stopping
            // times, provided the shoe suffices. This is for EV only.
            if (early) {
                double reward=(dbl?2:1)*s.stand(value,cards);
                EV out{reward,reward};
                out.add(1,next(cards,queue,remaining,0));
                return out;
            }
            unsigned tag=min(22,value)+(dbl?32:0);
            return next(cards,queue,remaining,(done<<6)|tag);
        };
        EV v=finish(h.value(),false,c);
        v.base=v.best='S';
        if (h.value()<21 && !(rank==1 && remaining<3)) {
            v.base=s.table(h,two);
            EV hit,dbl;
            // With no pending hand, a non-bust wins at most one unit. Keep
            // the reference action even if the bound rules it out for the DP.
            double upper=1;
            if (early && !queue && h.low>=12)
                s.draw(c,[&](int k,double p,const Cards&) {
                    if (h.low+k>21) upper-=2*p;
                });
            bool try_hit=queue || !early || v.base=='H' || upper>=v.opt-1e-12;
            bool try_double=two && (queue || !early || v.base=='D' || 2*upper>=v.opt-1e-12);
            if (try_hit || try_double) s.draw(c,[&](int k,double p,const Cards& r) {
                Total t=h.add(k);
                if (try_hit) hit.add(p,early && t.value()>=21 ? finish(t.value(),false,r) :
                                     play(r,t,false,false,queue,remaining,done));
                if (try_double) dbl.add(p,finish(t.value(),true,r));
            });
            if (try_hit) v.consider('H',hit);
            if (try_double) v.consider('D',dbl);
            if (pair && remaining) {
                if (s.table_split(rank)) v.base='P';
                v.consider('P',next(c,queue+2,remaining-1,done));
            }
        }
        if (s.budget && states()>=s.budget) throw Limit{};
        if (early) compact.emplace(small,v);
        else memo.emplace(key,v);
        return v;
    }
    EV solve(const Cards& c) {
        EV v=play(c,Total{}.add(rank).add(rank),true,true,0,3,0);
        double p=double(c.count[s.forbidden])/c.n;
        v.tab=(1-p)*v.tab-p;
        v.opt=(1-p)*v.opt-p;
        return v;
    }
};

EV joint_action(Joint& j, Cards c, Total h, bool two, bool pair, int pending, int rem) {
    if (!j.early) throw logic_error("replay requires integrated settlement");
    return j.play(c,h,two,pair,pending,rem,0);
}

// Conditional finite-shoe tests for 8,8. Dealer and player share the deck.
void eights(int n,u64 seed,int decks=1,int up=10,size_t cap=18000000) {
    Joint j(decks,up,8,cap);
    j.early=true;
    Cards c=Cards(decks).take(8).take(up).take(8);
    EV v;
    try {
        v=j.solve(c);
    } catch (Limit&) {
        cout<<"capped,,,,,"<<j.states()<<','<<j.s.dealer_cache.size()<<endl;
        return;
    }
    cout<<"solved,"<<v.base<<','<<v.best<<','<<v.tab<<','<<v.opt<<','
        <<j.states()<<','<<j.s.dealer_cache.size()<<endl;
    vector<uint8_t> stream{8,uint8_t(up),8};
    for (int k=1;k<=10;k++) stream.insert(stream.end(),c.count[k],k);
    Table t;
    t.c=rules(decks);
    t.st.init(t.c);
    t.sh.file=&stream;
    Rng rng;
    rng.seed(seed);
    Stats results[3];
    Round round;
    for (int i=0;i<n;i++) {
        for (int k=int(stream.size())-1;k>3;k--) swap(stream[k],stream[3+rng.below(k-2)]);
        t.sh.fp=0;
        t.sh.stride=1;
        t.round(round);
        double ref=round.net[0];
        if (ref!=replay(j.s,stream,c,false,&j)) throw logic_error("joint replay mismatch");
        double alt=replay(j.s,stream,c,true,&j);
        results[0].add(ref);
        results[1].add(alt);
        results[2].add(alt-ref);
    }
    for (auto r:results) cout<<"mc,"<<r.sum<<','<<r.sq<<'\n';
}

void boundary(int decks,int up,int rank,size_t cap,bool early) {
    Joint j(decks,up,rank,cap);
    j.early=early;
    try {
        EV v=j.solve(Cards(decks).take(up).take(rank).take(rank));
        cout<<"solved,"<<v.base<<','<<v.best<<','<<v.tab<<','<<v.opt;
    } catch (Limit&) {
        cout<<"capped,,,,";
    }
    cout<<','<<j.states()<<','<<j.s.dealer_cache.size()<<'\n';
}

// Exhaust all distinct permutations of the unseen multiset. The fixed-policy
// branch calls the original engine with the actual hidden card at position 3.
void miniature(int up,int rank,vector<uint8_t> cards) {
    sort(cards.begin(),cards.end());
    Joint j(1,up,rank,0);
    Cards c(1);
    c.count.fill(0);
    c.n=cards.size();
    for (int k:cards) c.count[k]++;
    EV exact=j.solve(c);
    Joint fast(1,up,rank,0);
    fast.early=true;
    EV reduced=fast.solve(c);
    if (abs(exact.tab-reduced.tab)>1e-12 || abs(exact.opt-reduced.opt)>1e-12)
        throw logic_error("early settlement changed EV");
    Table t;
    t.c=rules(1);
    t.st.init(t.c);
    Round rr;
    vector<uint8_t> stream{uint8_t(rank),uint8_t(up),uint8_t(rank)};
    t.sh.file=&stream;
    double sum=0;
    int n=0;
    do {
        stream.resize(3);
        stream.insert(stream.end(),cards.begin(),cards.end());
        stream.push_back(10); // guard against wraparound at exactly the last draw
        t.sh.stride=1;
        t.sh.fp=0;
        t.round(rr);
        if (t.sh.stride!=1) throw logic_error("miniature exhausted");
        sum+=rr.net[0];
        n++;
    } while (next_permutation(cards.begin(),cards.end()));
    if (abs(sum/n-exact.tab)>1e-12 || exact.opt<exact.tab-1e-12)
        throw logic_error("permutation check failed");
    cout<<rank<<','<<up<<','<<n<<','<<sum/n<<','<<exact.tab<<','<<exact.opt<<'\n';
}
} // namespace dp

int main(int argc,char** argv) {
    cout<<setprecision(17);
    if (argc==2 && string(argv[1])=="mini") {
        dp::miniature(10,8,{1,7,8,8,9,10,10,10,10,10,10,10,10});
        dp::miniature(1,1,{1,7,7,8,8,9,9,10,10});
        dp::miniature(6,5,{6,6,7,7,8,8,9,10,10});
        return 0;
    }
    if (argc==6 && (string(argv[1])=="pair" || string(argv[1])=="early")) {
        int d=stoi(argv[2]),u=stoi(argv[3]),a=stoi(argv[4]);
        if (d<1 || d>2 || u<1 || u>10 || a<1 || a>10 || !stoull(argv[5])) return 2;
        dp::boundary(d,u,a,stoull(argv[5]),string(argv[1])=="early");
        return 0;
    }
    if (argc==7 && string(argv[1])=="eights") {
        int d=stoi(argv[2]),u=stoi(argv[3]),n=stoi(argv[4]);
        if (d<1 || d>2 || u<1 || u>10 || n<2 || !stoull(argv[6])) return 2;
        dp::eights(n,stoull(argv[5]),d,u,stoull(argv[6]));
        return 0;
    }
    if (argc!=4) return 2;
    if (string(argv[1])=="eights" && stoi(argv[2])>=2) {
        dp::eights(stoi(argv[2]),stoull(argv[3]));
        return 0;
    }
    int decks=stoi(argv[1]),n=stoi(argv[2]);
    if (decks<0 || decks>2 || n<2) return 2;
    dp::experiment(decks,n,stoull(argv[3]));
}
