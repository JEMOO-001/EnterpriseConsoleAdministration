# Enterprise Console: Admin Control Center لـ ArcGIS Enterprise 11.4

> الهدف: صفحة واحدة للأدمن، تبقى **بديل كامل** لـ Portal UI و Server Manager و Admin Directories.
> بتجاوب على 3 أسئلة طول الوقت:
> 1. **إيه حالة كل حاجة دلوقتي؟** (Monitor + Health)
> 2. **البطء جاي منين بالظبط؟** (Performance Diagnosis)
> 3. **العملية دي عدّت على إيه ووقفت فين؟** (Tracing)
>
> ومعاهم: **أقدر أظبط أي حاجة من غير ما أفتح Portal UI** (Control).

---

## 0. المبادئ الأساسية

| # | المبدأ | معناه عمليًا |
|---|---|---|
| 1 | **Console مستقل عن الـ Portal** | لو الـ Portal وقع، الـ Console يفضل شغال ويقولك إيه اللي وقع. يعني الـ Health Checks تروح للـ Endpoints مباشرة وللـ OS، مش من خلال Portal. |
| 2 | **كل Request بيتسجل** | أي Call للـ Portal/Server: الوقت، المدة، النتيجة، الخطأ. |
| 3 | **كل عملية ليها Trace** | تشوف خطواتها واحدة واحدة وفين وقفت. |
| 4 | **مفيش تغيير من غير Dry-run + Snapshot** | قبل أي تعديل بتتحفظ نسخة من الحالة القديمة عشان ترجع. |
| 5 | **Escape Hatch** | لو في حاجة مش مبنية في الـ UI، تنفذها من **API Explorer** جوه الـ Console نفسه. |
| 6 | **صادق في الحدود** | Esri مبتديش Trace ID بين الـ Hops، فالـ "تتبع" لطلبات المستخدمين بيتم بالربط (Correlation) بالوقت والـ Service والـ User، مش Trace حقيقي. تفصيلها في القسم 6. |

---

## 1. نظرة عامة على المعمارية

```
                          ┌──────────────────────────────────────────┐
                          │              Console UI (React)          │
                          │ Overview │ Health │ Perf │ Content │ ... │
                          └───────────────────┬──────────────────────┘
                                              │ REST + WebSocket (live)
                          ┌───────────────────┴──────────────────────┐
                          │            Console Backend (FastAPI)      │
                          │  Auth │ Portal Client │ Trace Engine      │
                          │  Control Engine │ Alert Engine │ Explorer │
                          └───┬───────────┬─────────────┬────────────┘
                              │           │             │
              ┌───────────────┘           │             └───────────────┐
              ▼                           ▼                             ▼
     ┌─────────────────┐        ┌──────────────────┐          ┌──────────────────┐
     │   Collectors    │        │  Console DB      │          │ Actions (Control)│
     │ (Scheduler)     │ ─────▶ │ PostgreSQL       │ ◀─────── │ Portal / Server  │
     └───────┬─────────┘        │ (+TimescaleDB)   │          │ Admin APIs       │
             │                  └──────────────────┘          └──────────────────┘
             │
 ┌───────────┼────────────────────────────────────────────────────────┐
 │ Sources:  │                                                         │
 │  • Portal  (healthCheck, portaladmin, sharing)                      │
 │  • ArcGIS Server(s)  (healthCheck, admin API, statistics, logs)     │
 │  • Data Store(s)  (validate, status)                                │
 │  • Web Adaptor / IIS / Reverse Proxy / Load Balancer (logs, probes) │
 │  • OS (CPU/RAM/Disk/Network)  via windows_exporter / node_exporter  │
 │  • Enterprise Geodatabase (SQL Server/PostgreSQL/Oracle) read-only  │
 │  • SSL Certificates / DNS / Ports                                   │
 │  • Synthetic Probes (طلبات تجريبية بتقيس الزمن)                      │
 └─────────────────────────────────────────────────────────────────────┘
```

### أنواع الـ Collectors

| Collector | بيجمع إيه | كل قد إيه | المصدر |
|---|---|---|---|
| `health_probe` | Up/Down + زمن الرد لكل Component | 30–60 ث | Health endpoints |
| `latency_probe` | الـ Latency Waterfall (القسم 5.2) | 1–5 د | Synthetic requests |
| `service_stats` | Requests / Failed / Timeouts / Avg & Max time / Instances | 5 د | Server Admin statistics |
| `server_logs` | Errors & Warnings من Portal/Server | 1–2 د | Logs query API |
| `os_metrics` | CPU, RAM, Disk, Network, Handles | 15–30 ث | windows_exporter / agent |
| `iis_logs` | زمن الطلب عند الـ Web Adaptor | 1–5 د | IIS W3C logs (`time-taken`) |
| `db_metrics` | Connections, Locks/Blocking, Long queries, Size | 1–5 د | SQL read-only |
| `datastore_check` | Validate + حالة الـ Primary/Standby | 5–15 د | Server Admin + DataStore API |
| `cert_check` | تاريخ انتهاء الشهادات | يوميًا | Portal/Server SSL + TLS probe |
| `inventory_sync` | Items, Users, Groups, Dependencies | 15–60 د | Sharing API |
| `config_drift` | تغيّر في الإعدادات عن آخر Snapshot | 1 س | Admin APIs |
| `backup_check` | آخر Backup ناجح (webgisdr) | يوميًا | ملفات/Logs/Agent |

---

## 2. تغطية الـ Console لكل اللي في الـ Portal UI

الجدول ده هو **تعريف "الـ Console كافي"**: لو الصف مش متغطي، يبقى لسه محتاج الـ Portal UI.

### 2.1 Content (Items)
| العملية | ملاحظات |
|---|---|
| بحث/فلترة كل الـ Items (Type, Owner, Sharing, Modified, Tags, Views, Health) | من الـ Search API |
| عرض تفاصيل Item كاملة (JSON + Data JSON) | محرر JSON مع Validation |
| تعديل Title/Tags/Description/Thumbnail/Credits/Terms | `update` |
| تغيير Sharing (Private/Org/Public/Groups) | Bulk + Dry-run |
| نقل ملكية (Reassign) + نقل Folder | Bulk |
| Protect / Unprotect (Delete Protection) | |
| Content Status (Authoritative / Deprecated) | |
| حذف (مع فحص Dependencies الأول) | |
| إضافة/إزالة من Groups | |
| Dependencies: إيه بيستخدم إيه، وإيه اللي هيتأثر لو اتغير | القسم 7 |
| Items مكسورة (Layer URL ميت، Map مفقودة) | Validation |
| Usage / Views لكل Item | |

### 2.2 Users, Groups, Roles
| العملية | ملاحظات |
|---|---|
| إنشاء/تعطيل/تفعيل/حذف User | الحذف بيفحص المحتوى الأول |
| تغيير Role و User Type و Add-on Licenses | |
| Reset Password / Expiration | |
| آخر Login، Users خاملة | تقرير |
| إنشاء Groups، إدارة الأعضاء والـ Owner | |
| Custom Roles وPrivileges | |
| نقل محتوى user لـ user قبل الحذف | Wizard |

### 2.3 Servers & Services
| العملية | ملاحظات |
|---|---|
| قائمة الـ Federated Servers + Validate | |
| قائمة كل الـ Services + حالتها (Started/Stopped) + Folder | |
| Start / Stop / Restart / Delete لخدمة أو Bulk | Restart = Stop ثم Start |
| ضبط Pooling: Min/Max Instances, Timeouts, Recycle Interval | مع تحذير الذاكرة |
| ضبط Capabilities والـ Parameters للخدمة | |
| Permissions للخدمة (Roles) | |
| Statistics لكل خدمة (Requests, Errors, Time) | |
| Service Logs للخدمة | |
| Clusters & Machines: حالتهم والتحكم فيهم | |
| Folders: إنشاء/حذف/Permissions | |

### 2.4 Data Stores & Databases
| العملية | ملاحظات |
|---|---|
| قائمة Data Items المسجلة + Validate | `validateAllDataItems` |
| حالة Relational / Tile Cache / Spatiotemporal / Graph / Object Store | |
| Sessions/Locks/Long queries على الـ Enterprise GDB | |
| مساحة التخزين ونموها | |

### 2.5 Organization Settings & Security
| العملية | ملاحظات |
|---|---|
| General, Home page, Gallery, Map, Utility Services | |
| Security Policy: Password policy, Anonymous access, Allowed origins (CORS), Trusted servers, Redirect URIs | |
| Identity Providers (SAML / OIDC / AD) | عرض + تعديل حذر |
| Token settings (مدة الصلاحية) | |
| SSL Certificates: عرض + تواريخ الانتهاء + الـ Import | الـ Import يحتاج رفع ملف |
| Web Adaptors المسجلة | |
| Licenses و Expiry | |
| Webhooks | |

### 2.6 System Operations
| العملية | ملاحظات |
|---|---|
| Logs Center (Portal + Server + Console) | القسم 8 |
| Log Levels (مؤقت وبيرجع تلقائي) | القسم 8.3 |
| Indexer / Re-index الـ Portal search | |
| Backups: حالة وآخر نجاح، وتشغيل `webgisdr` | محتاج Ops Agent (6.4) |
| Restart للـ Windows Services (Portal / Server / DataStore / IIS) | محتاج Ops Agent |
| Patches / Versions لكل Component | عرض |

### 2.7 Escape Hatch
**API Explorer**: اختار أي Endpoint من Portal/Server/DataStore، حط Parameters، نفّذ، وشوف النتيجة وكل ده بيتسجل في الـ Trace والـ Audit. (القسم 11)

---

## 3. الـ Health Check Model

### 3.1 الحالات
| الحالة | المعنى |
|---|---|
| 🟢 Healthy | كل الفحوصات ناجحة والزمن في الحد الطبيعي |
| 🟡 Degraded | شغال بس فيه بطء أو Warning أو فحص ثانوي فاشل |
| 🔴 Down | الفحص الأساسي فاشل |
| ⚪ Unknown | الـ Collector نفسه فشل (مش لازم الـ Component واقع) |

> **Unknown مختلفة عن Down.** لو الـ Collector مش قادر يوصل، الـ Console بيوضح ده بدل ما يقولك إن كل حاجة واقعة.

### 3.2 طبقات الفحص (من تحت لفوق)

```
Layer 5  Content        Items مكسورة، Dependencies، Sharing غلط
Layer 4  Services       حالة كل Service، Errors، Timeouts، Instances
Layer 3  Platform       Portal, Server, DataStore, Federation, Indexer
Layer 2  Gateway        Web Adaptor, IIS, Reverse Proxy, Load Balancer, DNS, SSL
Layer 1  Infrastructure CPU, RAM, Disk, Network, Database, Time sync
```

**القاعدة:** لو Layer تحت مشكلة، الـ Console بيعرض Layer فوق كـ "متأثر" بدل ما يطلّع 50 Alert منفصلين (Dependency-aware alerting).

### 3.3 قائمة الفحوصات

#### Layer 1: Infrastructure
| الفحص | الطريقة | Warning | Critical |
|---|---|---|---|
| CPU | windows_exporter | > 80% لمدة 10 د | > 95% لمدة 5 د |
| RAM | نفس الشيء | > 85% | > 95% |
| Disk Free (كل Drive: Portal content, Server dirs, Logs, DB) | نفس الشيء | < 20% | < 10% |
| Disk Latency | Perf counters | > 20 ms | > 50 ms |
| Network Errors / Drops | Perf counters | أي زيادة | زيادة مستمرة |
| Time Sync بين الـ Machines | مقارنة الساعات | > 2 ث | > 30 ث (بيكسر Tokens) |
| Pending Reboot | Registry | موجود | - |
| DB Connectivity و Response | `SELECT 1` | > 200 ms | فشل |
| DB Blocking / Long Query | DMVs / pg_stat | Query > 30 ث | Blocking > 60 ث |

#### Layer 2: Gateway
| الفحص | الطريقة | Warning | Critical |
|---|---|---|---|
| DNS Resolution | resolver | > 100 ms | فشل |
| TCP Ports (443, 7443, 6443, 2443, 5432…) | connect | بطيء | مقفول |
| SSL Expiry (كل الشهادات) | TLS probe + Portal API | < 30 يوم | < 7 أيام |
| Web Adaptor Alive | `GET /portal/webadaptor` و `/server/webadaptor` | - | فشل |
| IIS App Pool | Status / Recycles | Recycles زيادة | Stopped |
| Reverse Proxy / LB | probe على الـ Public URL | - | فشل |

#### Layer 3: Platform
| الفحص | Endpoint (تحقق منه على 11.4) | ملاحظات |
|---|---|---|
| Portal Health | `/portal/portaladmin/healthCheck?f=json` | |
| Portal Machines | `/portaladmin/machines` | HA لو موجود |
| Portal Indexer | `/portaladmin/system/indexer` | لو الـ Index متأخر، البحث بيبقى غلط |
| Server Health | `/server/rest/info/healthCheck?f=json` | لكل Server |
| Server Machines | `/server/admin/machines/{m}/status` | configured vs real state |
| Federation Valid | `/portaladmin/federation/servers/validate` | |
| Data Store Validate | `/server/admin/data/validateAllDataItems` | |
| Hosted Layers DB (Relational DS) | DataStore status | Primary/Standby |
| License Expiry | `/portaladmin/system/licenses` | |
| Token Service شغال | `generateToken` فعلي | بيقيس الزمن |

#### Layer 4: Services
لكل Service (أو للـ Pinned Services المهمة):
| الفحص | Warning | Critical |
|---|---|---|
| Status ≠ Started | - | أي خدمة مفروض شغالة |
| Failed Requests % | > 2% | > 10% |
| Timeouts | > 0 | > 1% |
| Avg Response | > 2× Baseline | > 5× Baseline |
| Max Response | > 30 ث | > 60 ث |
| Instances: بتوصل لـ Max باستمرار | > 80% من الوقت | 100% (طوابير) |
| Instance Creation بطيء (Cold Start) | > 5 ث | > 20 ث |
| Synthetic Query ناجح | بطيء | فشل |

#### Layer 5: Content
| الفحص | Severity |
|---|---|
| Layer URL مكسور / Service ميتة | Critical |
| Experience/Map بيشاور على Item اتحذف | Critical |
| Public Item فيه Layer خاصة | Critical |
| Experience متشارك مع Group، والـ Maps/Layers اللي جواه مش متشاركة مع نفس الـ Group | Critical |
| Item عام ومش مسموح بسياسة المؤسسة | Warning |
| Owner معطل أو محذوف | Warning |
| Metadata ناقصة | Warning |
| Items خاملة أو يتيمة | Info |

### 3.4 Health Score
كل Component بياخد Score من 0–100 (الخصم حسب Severity)، والـ Overview بيعرض خريطة حرارية (Heatmap) من الـ Components. الـ Score لتسهيل القراءة السريعة بس، والتفاصيل دايمًا في الفحوصات نفسها.

---

## 4. Overview Page (الصفحة الأولى)

```
┌────────────────────────────────────────────────────────────────────────┐
│ ArcGIS Enterprise 11.4          Last check: 12s ago        [Refresh]   │
├────────────────────────────────────────────────────────────────────────┤
│  OVERALL: 🟡 Degraded         Active Incidents: 2     Open Alerts: 5   │
├──────────────┬─────────────┬─────────────┬──────────────┬──────────────┤
│ Infra   🟢   │ Gateway 🟡  │ Platform 🟢 │ Services 🟡  │ Content 🔴   │
│ CPU 42%      │ SSL: 12d    │ Portal OK   │ 3 slow       │ 14 broken    │
│ RAM 71%      │ WA OK       │ Server OK   │ 1 timeouts   │ 3 exposed    │
│ Disk 63%     │ LB OK       │ DS OK       │ 0 stopped    │              │
├──────────────┴─────────────┴─────────────┴──────────────┴──────────────┤
│ 🐢 Slowness Right Now                                                   │
│   Top suspect: Server-01 → Service "Parcels/MapServer"                  │
│   Reason: Instances 8/8 saturated, avg 6.2s (baseline 0.9s)             │
│   [Open Investigation]                                                  │
├────────────────────────────────────────────────────────────────────────┤
│ Response Time (24h)  ▁▂▂▃▃▂▂▅▇█▆▃▂   Requests ▂▃▃▄▄▅▅▆▇▇▅▃                │
├────────────────────────────────────────────────────────────────────────┤
│ Recent Changes  (من عمل إيه)         Recent Failures (Traces)           │
│  10:42 ali  Share 120 items ✔        10:51 Bulk Share #a91f ✖ step 47   │
│  10:15 Restart Parcels ✔             10:20 Sync #77c2 ✖ Portal 498      │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Performance Diagnosis: "البطء جاي منين؟"

ده أهم جزء. الفكرة: **نقسم مسار الطلب لمراحل، ونقيس كل مرحلة لوحدها**، فالفرق بين مرحلتين يقولك المرحلة المسؤولة.

### 5.1 مسار الطلب

```
Client ─▶ DNS ─▶ Load Balancer ─▶ Reverse Proxy ─▶ Web Adaptor (IIS)
       ─▶ Portal / ArcGIS Server ─▶ Service Instance (SOC)
       ─▶ Data Store / Enterprise DB ─▶ Storage
```

### 5.2 Latency Waterfall (Synthetic Probes)

كل 1–5 دقايق الـ Console بيبعت نفس الطلب الخفيف عبر كل Hop:

| # | Probe | الهدف |
|---|---|---|
| P1 | `https://server-host:6443/arcgis/rest/info?f=json` | Server مباشرة (بدون WA) |
| P2 | `https://host/server/rest/info?f=json` (عبر Web Adaptor) | |
| P3 | نفس الطلب عبر Public URL / LB | |
| P4 | `…/MapServer/0/query?where=1=0&returnCountOnly=true` | خدمة حقيقية، بدون جهد DB تقريبًا |
| P5 | `…/MapServer/0/query?where=1=1&returnCountOnly=true` | خدمة + DB |
| P6 | Query مباشر على الـ DB | DB لوحدها |
| P7 | `generateToken` | Token Service / Authentication |
| P8 | Portal `search?q=*&num=1` | Portal + Indexer |

وكل Probe بيتقسم لـ: **DNS / TCP Connect / TLS / TTFB / Download**.

**الحساب:**
```
LB/Proxy overhead   = P3 − P2
Web Adaptor overhead= P2 − P1
Service overhead    = P4 − P1
DB/Data overhead    = P5 − P4
DB لوحدها           = P6   (لو P5−P4 كبيرة و P6 صغيرة، يبقى المشكلة في الـ Service↔DB (Connection pool / Network))
Auth overhead       = P7
Portal Search       = P8   (لو بطيء: Indexer/Elasticsearch)
```

**العرض:**
```
Total: 2,840 ms    Baseline: 900 ms     (+215%)
 DNS         ▏ 12
 LB/Proxy    ▏ 40
 Web Adaptor ▎ 60
 Server      █ 110
 Service     ███████████████████████ 1,900   ← الأكبر (+1,700 عن Baseline)
 DB          ▍ 280
 Download    ▏ 438
```
مع **Baseline** (متوسط/Percentile من آخر 7–14 يوم لنفس الساعة) عشان تعرف إيه الطبيعي.

### 5.3 Service Performance Table

| Service | Req/min | Failed % | Timeouts | Avg | P95 | Max | Instances (avg/max) | Cold Starts | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Parcels/MapServer | 420 | 0.4 | 3 | 6.2s | 14s | 58s | **8/8** | 2 | 🔴 Saturated |
| Roads/FeatureServer | 90 | 0 | 0 | 0.3s | 0.8s | 2s | 1/4 | 0 | 🟢 |

**الـ Verdict بيتحسب تلقائيًا:**
- Instances على الحد الأقصى + Avg عالي ⇒ **Saturated**: زوّد Max Instances أو حسّن الـ Service.
- Cold Starts كتير ⇒ **Min Instances = 0**: اعمل Min = 1 للخدمات المهمة.
- Max Time عالي لكن Avg طبيعي ⇒ **طلبات ثقيلة معينة** (Extent كبير/ Where معقدة).
- Timeouts + DB Blocking ⇒ **المشكلة في الـ DB**.
- Failed عالية بعد Restart ⇒ **Instance Creation Failure**.

> الـ Metrics من Usage Reports / Statistics (مثل `RequestCount`, `RequestsFailed`, `RequestsTimedOut`, `RequestAvgResponseTime`, `RequestMaxResponseTime`, `ServiceActiveInstances`)، والقائمة بتختلف، فتحقق منها على 11.4.

### 5.4 Top-N Reports
- أبطأ 10 Services (Avg و P95) آخر ساعة / يوم / أسبوع
- أكتر Services أخطاء وTimeouts
- أكتر Users/IPs استهلاكًا (من الـ Logs / IIS)
- أثقل Requests (Query الأطول)
- Services بتتأثر بعد Restart أو في ساعة معينة (Heatmap بالساعات)
- Services اللي Min Instances = 0 وبتعمل Cold Start
- Hosted Layers الأكبر والأبطأ

### 5.5 Resource Correlation
لما تفتح خدمة بطيئة، الـ Console بيعرض على نفس الـ Timeline:
- Response time للخدمة
- Requests لنفس الفترة
- CPU/RAM للـ Machine
- DB: Connections / Blocking / Long queries
- الـ Errors في الـ Logs
- أي **Change** حصل (Restart، تغيير Instances، Deployment، Patch) كعلامة رأسية على الرسم

عشان تشوف بسرعة: *"البطء بدأ 10:42، وبعد تغيير Max Instances بدقيقتين"*.

### 5.6 Anomaly Detection (بسيط وفعّال)
- مقارنة بالـ Baseline لنفس اليوم/الساعة (مش قيمة ثابتة).
- Alert لو القيمة > Baseline + 3σ أو > 2.5× P95 لمدة N دقائق.

### 5.7 Runbook: العَرَض → السبب المحتمل → أين تشوف

| العَرَض | الأسباب المحتملة | الفحص في الـ Console |
|---|---|---|
| كل حاجة بطيئة | CPU/RAM، Disk، DB، Network، LB | Overview → Waterfall |
| Portal Home بطيء، الـ Services سريعة | Portal Indexer / Portal DB / Portal Machine | P8، Portal logs، Indexer status |
| Login بطيء | Identity Store (AD/SAML)، Token Service | P7، Auth logs |
| خدمة واحدة بطيئة | Instances مشبّعة، Query ثقيل، Index ناقص | Service table + DB Long queries |
| أول طلب بعد فترة بطيء | Cold Start (Min = 0) | Cold Starts column |
| Timeouts عشوائية | DB Blocking، Network، LB Idle Timeout | DB metrics + Waterfall |
| Hosted Layers بطيئة | Relational Data Store (RAM/Disk/Connections) | Data Store check |
| Tiles/Basemap بطيئة | Tile Cache DS، Proxy، CDN | probe على Tile |
| بطء بعد Patch/Restart | Services لسه بتعمل Warm-up | Timeline + Changes |
| أخطاء 498/499 كتير | Time Sync، Token expiry، Federation | Time Sync check + Federation |
| فجأة 502/504 | Web Adaptor / IIS / LB | IIS logs + Gateway Layer |

---

## 6. Tracing: "عدّى من أي وعمل إيه ووقف فين؟"

في نوعين من التتبع، ولازم نفرق بينهم:

### 6.1 Operation Trace (للعمليات اللي الـ Console بينفذها): Trace كامل ✔

أي عملية (Bulk Share, Reassign, Sync, Validation, Restart, Import…) بتاخد **`trace_id`**، وبتتقسم لـ Steps:

```json
{
  "trace_id": "a91f-3c20",
  "operation": "bulk_share",
  "actor": "admin",
  "started_at": "2026-10-06T10:51:02Z",
  "status": "failed",
  "summary": {"total": 120, "ok": 46, "failed": 1, "skipped": 73},
  "steps": [
    {"n": 1,  "name": "validate_input",    "status": "ok",     "ms": 12},
    {"n": 2,  "name": "check_dependencies","status": "ok",     "ms": 840},
    {"n": 3,  "name": "snapshot_before",   "status": "ok",     "ms": 1210},
    {"n": 4,  "name": "dry_run_confirmed", "status": "ok",     "ms": 0},
    {"n": 47, "name": "share item 7d3c…",  "status": "failed", "ms": 30112,
     "request":  {"method": "POST", "url": ".../items/7d3c.../share", "params": {"everyone": "true"}},
     "response": {"http": 200, "portal_error": {"code": 400, "message": "…"}},
     "retries": 3, "error_class": "PORTAL_API_ERROR"},
    {"n": 48, "name": "share item 91aa…", "status": "skipped","reason": "stop_on_error"}
  ]
}
```

**الواجهة (Trace Viewer):**
```
Trace a91f-3c20  Bulk Share (120 items)           ✖ FAILED at step 47/124
─────────────────────────────────────────────────────────────────────────
 ✔ 1  Validate input                                   12 ms
 ✔ 2  Check dependencies                              840 ms
 ✔ 3  Snapshot before                               1,210 ms
 ✔ 4  Dry-run confirmed                                 –
 ✔ 5–46  Share items (42 ok)                       38.2 s
 ✖ 47 Share item "Parcels Map" (7d3c…)            30.1 s  (3 retries)
        └─ Portal replied HTTP 200 but body has error 400
        └─ "…"   ← الرسالة الأصلية كاملة
        └─ Likely cause: item owned by disabled user
        └─ Suggested: Reassign owner first
 ⏭ 48–120 Skipped (policy: stop_on_error)
─────────────────────────────────────────────────────────────────────────
 [Retry from step 47] [Retry failed only] [Skip & continue] [Rollback 46 changes]
```

**اللي بنسجله في كل Step:**
- الاسم، الهدف (Item/Service/User)، الوقت بالـ ms
- الـ Request (بعد إخفاء الـ Token وكلمات السر)
- الـ Response: HTTP code + **error جوه الـ Body** (لأن الـ Portal بيرجع 200 مع error)
- عدد الـ Retries وسببها
- الحالة: `pending / running / ok / failed / skipped / rolled_back`
- تصنيف الخطأ (`error_class`) و **سبب مرجح + حل مقترح**

**سياسة الخطأ (بتختارها قبل التنفيذ):**
| Policy | السلوك |
|---|---|
| `stop_on_error` | يقف عند أول فشل (الافتراضي للعمليات الخطيرة) |
| `continue_on_error` | يكمل ويجمّع الأخطاء |
| `threshold` | يقف لو الفشل > N% |

**كل عملية Idempotent وقابلة للاستئناف:** لو الـ Console نفسه وقع في النص، الـ Trace بيفضل محفوظ، وتقدر تكمل من آخر Step ناجح.

### 6.2 Request Forensics (للمشاكل عند المستخدمين): Correlation ⚠️

Esri مبتحطش Trace ID بين الـ Web Adaptor والـ Server والـ DB، فمقدرش نتتبع طلب مستخدم واحد حرفيًا. اللي نقدر نعمله هو **Investigation Window**:

> اختار: (خدمة / User / IP) + (من وقت لوقت)  ⟵ الـ Console يجمع في Timeline واحدة:

| المصدر | بيدي إيه |
|---|---|
| IIS / Reverse Proxy logs | الطلب وصل؟ Status؟ `time-taken`؟ |
| Server logs | Errors/Warnings للخدمة، Timeouts، Instance creation |
| Service statistics | Requests/Failed/Max time في الفترة |
| Portal logs | Auth / Sharing / Token errors |
| OS metrics | CPU/RAM/Disk في نفس اللحظة |
| DB metrics | Blocking / Long queries |
| Console Changes | أي تغيير حصل قبلها |

والنتيجة: *"الـ Request وصل الـ IIS 10:42:03 (time-taken 31s)، وفي نفس الوقت Server log فيه Timeout للخدمة X، وDB كان فيه Blocking 28 ثانية ⇒ المشكلة DB Blocking"*.

### 6.3 تصنيف الأخطاء (Error Taxonomy)

| `error_class` | أمثلة | الإجراء |
|---|---|---|
| `NETWORK` | Timeout, DNS, Connection refused | Retry + افحص Gateway |
| `TLS` | Cert expired / untrusted | افحص الشهادات |
| `AUTH_TOKEN` | 498 Invalid token، 499 Token required | تجديد Token تلقائي ثم Retry مرة |
| `PERMISSION` | 403 / privilege مفقود | توضيح الـ Privilege المطلوب |
| `NOT_FOUND` | Item/Service مش موجود | تحديث الجرد |
| `PORTAL_API_ERROR` | 200 + error في الـ Body | عرض الرسالة الأصلية كاملة |
| `SERVER_ERROR` | 5xx | Retry بـ Backoff ثم Alert |
| `RATE_LIMIT` | Too many requests | تقليل التوازي |
| `VALIDATION` | مدخلات غلط | يتوقف قبل أي Call |
| `DEPENDENCY_CONFLICT` | حذف شيء مستخدم | منع + عرض المتأثرين |
| `CONSOLE_INTERNAL` | Bug عندنا | Stack trace + Trace ID |

### 6.4 Ops Agent (اختياري لكن مهم لو عايز Console يكفي)

بعض العمليات مش متاحة بالـ REST: Restart للـ Windows Services، تشغيل `webgisdr`، قراءة IIS logs، Performance Counters.

الحل: **Agent صغير** على كل Machine (Python service) بيعمل:
- جمع Metrics و Logs (Read-only افتراضيًا)
- تنفيذ **Allow-list** من الأوامر بس (Restart service X، Run webgisdr بـ Config ثابت)
- كل أمر بيتسجل في الـ Trace

مفيش Agent؟ الـ Console بيعرض الأمر جاهز بـ "Copy" وتنفذه بنفسك، والـ Health Check بيتأكد إنه اتنفذ.

---

## 7. Content & Dependencies

### 7.1 Items Explorer
أعمدة قابلة للتخصيص: Title, Type, Owner, Sharing, Groups, Created, Modified, Views, Size, Health, Dependencies count, Tags.
فلاتر محفوظة (Saved Views) مثل: *"Public items modified this month"*، *"Experiences with broken deps"*.

### 7.2 Item Detail (Tabs)
`Overview | Data JSON | Sharing | Dependencies | Usage | Health | History | Raw API`

### 7.3 Dependency Graph
```
Experience "City Portal"
 ├─ Web Map "Zoning"            (Org)      🟢
 │   ├─ Layer "Parcels"  → Parcels/MapServer      (Server-01)  🔴 slow
 │   └─ Layer "Zones"    → hosted FeatureLayer  (Relational DS) 🟢
 └─ Web Map "Roads"             (Private)  🟡 ← Experience عام ومعتمد على Map خاصة
```
- **Impact Analysis**: "لو وقفت الخدمة دي، إيه Maps وExperiences هتتأثر؟"
- **Reverse Lookup**: "الـ Layer دي مستخدمة في إيه؟"
- طريقة الاستخراج: قراءة `/data` لكل Experience وWeb Map واستخراج Item IDs و URLs، مع `relatedItems` كمصدر إضافي. (شكل الـ JSON بيختلف بين Experience Builder versions، فاعمل Parser لـ 11.4 وتوقع إنه يتحدث).
- ربط البطء بالمحتوى: الخدمة البطيئة (من القسم 5) بتظهر معاها الـ Items المتأثرة.

### 7.4 Sharing Matrix
جدول: Items × (Private / Org / Public / Group A / Group B…) تقدر تعدّل منه مباشرة، مع اكتشاف التعارضات (Public فوقه Dependencies خاصة).

---

## 8. Logs Center

### 8.1 Unified Log Viewer
- مصادر: Portal، Server (كل Machine)، Data Store، IIS، Console، Agent.
- فلاتر: الوقت، Level، Source، Service، User، IP، Request، نص حر، Trace ID.
- **Live Tail** (WebSocket).
- Group by Message (Pattern) عشان 5,000 خطأ يبقوا 5 أنواع.
- من أي Log تقفز لـ Timeline الـ Investigation (القسم 6.2).

### 8.2 التخزين
- مش بنخزن كل الـ Logs. بنسحبها **على الطلب** من الـ APIs، ونخزن **الأخطاء والتحذيرات** + Patterns مجمّعة (Retention 30–90 يوم).
- الـ Metrics: Raw 14 يوم، Rollups (5 د / ساعة) سنة.

### 8.3 Temporary Debug
زر **"Enable detailed logging for 15 min"**: بيرفع Log Level (مثلاً FINE) على Server/Portal، ويرجّعه **تلقائيًا** بعد المدة (حتى لو الـ Console وقع، بيتسجل Job الرجوع). السبب: الـ Logging التفصيلي بيبطّأ النظام.

---

## 9. Alerts & Incidents

### 9.1 Alert Rules (أمثلة)
| Rule | Condition | Severity | Channel |
|---|---|---|---|
| Portal Down | healthCheck فشل 3 مرات | Critical | Email + Teams |
| SSL Expiring | < 30 / 14 / 7 أيام | Warning → Critical | Email |
| Service Saturated | Instances = Max لـ 10 د + Avg > 3× | Warning | Teams |
| Disk Low | < 10% | Critical | Email |
| Federation Broken | Validate فشل | Critical | Email + Teams |
| Bulk Operation Failed | Trace failed | Warning | In-app |
| Broken Items > N | Layer URLs ميتة | Warning | Daily digest |
| Time Drift | > 30 ث | Critical | Email |
| Backup Missing | مفيش Backup ناجح 24 س | Critical | Email |

### 9.2 تقليل الضوضاء
- **Dedup**: نفس الـ Alert مبيتبعتش 100 مرة.
- **Dependency-aware**: لو Server واقع، متبعتش Alert لكل Service.
- **Maintenance Window**: وقت الصيانة بتسكّت الـ Alerts.
- **Incident**: مجموعة Alerts مترابطة تتفتح كـ Incident واحد فيه Timeline وملاحظات وحل.

---

## 10. Safety & Governance

| الآلية | التفصيل |
|---|---|
| **Dry-run** | أي تغيير جماعي يعرض الأول: إيه هيتغير + إيه هيتأثر (Dependencies). |
| **Snapshot قبل التغيير** | حفظ Item JSON / Service JSON / Settings القديمة. |
| **Rollback** | يرجّع من الـ Snapshot (Sharing, Owner, Properties, Service config). *الحذف لا يمكن الرجوع عنه إلا من Backup، فالـ Console بيطلب تأكيد بكتابة اسم الشيء.* |
| **Protected List** | Items/Services مهمة ممنوع تتغير أو تتحذف إلا بخطوة إضافية. |
| **Read-only Mode** | زر يقفل كل الـ Control ويسيب الـ Monitoring. |
| **Config Drift Detection** | لو حد غيّر إعداد من الـ Portal UI، الـ Console يلاحظ ويسجل "تغيير خارجي". |
| **Secrets** | Environment / Secret Manager، مش في الكود ولا في الـ DB كنص عادي. |
| **Redaction** | Tokens وPasswords بتتشال من الـ Traces والـ Logs. |
| **Network** | شغّله على Internal Server بس، HTTPS، مع IP allow-list؛ لأنه بيحمل صلاحيات أدمن كاملة. |
| **Auth** | دخول بـ Portal (OAuth/Admin login) مع التأكد من Role = Administrator، **و Break-glass Local Account** يشتغل لو الـ Portal واقع. |
| **Service Account** | حساب أدمن مخصص للـ Console، واتسجل فيه كل Action (Actor الحقيقي بيتسجل من اللي سجل دخول للـ Console). |

---

## 11. API Explorer (الـ Escape Hatch)

- Dropdown: Portal Sharing / Portal Admin / Server Admin / Server REST / DataStore Admin.
- اختيار Endpoint من قائمة (مع Search) أو كتابة Path.
- نموذج Parameters (Key/Value أو JSON).
- **Safe mode**: `GET` بيتنفذ على طول، `POST` بيطلب تأكيد و **Preview** ويتسجل Trace.
- حفظ Requests مفضلة (Saved Requests) و Templates.
- عرض الـ Response منسّق + Copy as `curl` / Python.

ده بيضمن إنك **مش هتحتاج الـ Portal UI** حتى لو في Operation نادرة مش مبنية لها شاشة.

---

## 12. نموذج البيانات (Console DB)

```sql
-- المكونات والفحوصات
CREATE TABLE components (
  id TEXT PRIMARY KEY, kind TEXT, name TEXT, url TEXT, layer INT,
  parent_id TEXT REFERENCES components(id), meta JSONB
);
CREATE TABLE health_results (
  ts TIMESTAMPTZ, component_id TEXT, check_name TEXT,
  status TEXT, value DOUBLE PRECISION, message TEXT, duration_ms INT
);                                  -- Hypertable لو TimescaleDB
CREATE TABLE metrics (
  ts TIMESTAMPTZ, component_id TEXT, name TEXT,
  value DOUBLE PRECISION, labels JSONB
);
CREATE TABLE probe_results (
  ts TIMESTAMPTZ, probe TEXT, ok BOOLEAN,
  dns_ms INT, tcp_ms INT, tls_ms INT, ttfb_ms INT, download_ms INT, total_ms INT,
  http_status INT, error TEXT
);
CREATE TABLE service_stats (
  ts TIMESTAMPTZ, server TEXT, service TEXT,
  requests INT, failed INT, timeouts INT,
  avg_ms INT, max_ms INT, instances_avg REAL, instances_max INT, cold_starts INT
);
CREATE TABLE baselines (
  metric TEXT, scope TEXT, dow INT, hour INT, p50 REAL, p95 REAL, stddev REAL,
  PRIMARY KEY (metric, scope, dow, hour)
);

-- المحتوى
CREATE TABLE items (item_id TEXT PRIMARY KEY, title TEXT, type TEXT, owner TEXT,
  access TEXT, created TIMESTAMPTZ, modified TIMESTAMPTZ, num_views INT,
  tags TEXT[], raw JSONB, last_synced TIMESTAMPTZ, is_deleted BOOLEAN DEFAULT FALSE);
CREATE TABLE item_groups (item_id TEXT, group_id TEXT, PRIMARY KEY (item_id, group_id));
CREATE TABLE dependencies (parent_id TEXT, child_id TEXT, child_url TEXT, relation TEXT,
  PRIMARY KEY (parent_id, child_id, child_url));
CREATE TABLE validation_issues (id BIGSERIAL PRIMARY KEY, item_id TEXT, rule TEXT,
  severity TEXT, message TEXT, details JSONB, status TEXT DEFAULT 'open',
  first_seen TIMESTAMPTZ DEFAULT now(), last_seen TIMESTAMPTZ DEFAULT now());

-- التتبع والتغييرات
CREATE TABLE traces (
  trace_id TEXT PRIMARY KEY, operation TEXT, actor TEXT, status TEXT,
  policy TEXT, params JSONB, started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ,
  total_steps INT, ok_steps INT, failed_steps INT
);
CREATE TABLE trace_steps (
  trace_id TEXT REFERENCES traces, n INT, name TEXT, target TEXT, status TEXT,
  started_at TIMESTAMPTZ, duration_ms INT, retries INT,
  request JSONB, response JSONB, error_class TEXT, error_message TEXT, hint TEXT,
  PRIMARY KEY (trace_id, n)
);
CREATE TABLE snapshots (id BIGSERIAL PRIMARY KEY, trace_id TEXT, kind TEXT,
  target_id TEXT, before JSONB, after JSONB, ts TIMESTAMPTZ DEFAULT now());
CREATE TABLE audit_log (id BIGSERIAL PRIMARY KEY, ts TIMESTAMPTZ DEFAULT now(),
  actor TEXT, action TEXT, target TEXT, trace_id TEXT, result TEXT, external BOOLEAN DEFAULT FALSE);

-- التنبيهات
CREATE TABLE alert_rules (id SERIAL PRIMARY KEY, name TEXT, condition JSONB,
  severity TEXT, channels TEXT[], enabled BOOLEAN DEFAULT TRUE);
CREATE TABLE alerts (id BIGSERIAL PRIMARY KEY, rule_id INT, component_id TEXT,
  severity TEXT, message TEXT, opened_at TIMESTAMPTZ, closed_at TIMESTAMPTZ, incident_id BIGINT);
CREATE TABLE incidents (id BIGSERIAL PRIMARY KEY, title TEXT, status TEXT,
  opened_at TIMESTAMPTZ, closed_at TIMESTAMPTZ, notes JSONB);
CREATE TABLE maintenance_windows (id SERIAL PRIMARY KEY, scope TEXT, starts TIMESTAMPTZ, ends TIMESTAMPTZ);

-- إعدادات الـ Console
CREATE TABLE pinned_services (service TEXT PRIMARY KEY, probe_url TEXT, threshold_ms INT);
CREATE TABLE config_snapshots (id BIGSERIAL PRIMARY KEY, scope TEXT, config JSONB, hash TEXT, ts TIMESTAMPTZ DEFAULT now());
```

---

## 13. Backend API (FastAPI)

| Group | Endpoints |
|---|---|
| Health | `GET /api/health/overview` · `/health/components/{id}` · `/health/history` |
| Performance | `GET /api/perf/waterfall` · `/perf/services` · `/perf/top` · `/perf/baseline` · `POST /perf/investigate` |
| Traces | `GET /api/traces` · `/traces/{id}` · `POST /traces/{id}/retry` · `/resume` · `/rollback` |
| Content | `GET /api/items` · `/items/{id}` · `/items/{id}/dependencies` · `/items/{id}/impact` |
| Control | `POST /api/control/{sharing\|reassign\|delete\|update}/preview` و `/apply` |
| Users/Groups | `GET/POST/PATCH /api/users` · `/groups` · `/roles` |
| Services | `GET /api/services` · `POST /api/services/{id}/{start\|stop\|restart}` · `PATCH /services/{id}/pooling` |
| Infra | `GET /api/servers` · `/machines` · `/datastores` · `POST /datastores/validate` |
| Security | `GET /api/security/certs` · `/security/settings` · `PATCH …` |
| Logs | `GET /api/logs/query` · `WS /api/logs/tail` · `POST /api/logs/debug-window` |
| Alerts | `GET /api/alerts` · `/incidents` · `POST /alerts/rules` · `/maintenance` |
| Explorer | `POST /api/explorer/execute` · `GET /explorer/catalog` · `/explorer/saved` |
| Ops Agent | `POST /api/agent/{machine}/run` (Allow-list فقط) |
| System | `GET /api/system/self-health` (صحة الـ Console نفسه) · `POST /api/system/readonly` |

---

## 14. الـ Portal Client (قلب الـ Backend)

كل Call بيعدي من Client واحد بيضمن:

```
request ─▶ add token ─▶ send (timeout) ─▶ parse
          ├─ HTTP != 2xx          → classify (5xx/NETWORK) → retry w/ backoff
          ├─ body.error exists    → classify (498/499 → refresh token → retry once)
          │                          other → PORTAL_API_ERROR (no blind retry)
          └─ ok                   → record span (duration, size) → return
```

- **فحص `error` في الـ Body دايمًا** (200 مع error شائع جدًا).
- **Token Manager**: تخزين وتجديد قبل الانتهاء + تفرقة Token لكل Portal/Server (Federated tokens).
- **Retry**: Exponential backoff + Jitter، بس على الـ Idempotent والأخطاء المؤقتة.
- **Concurrency Limit** وRate Limiter عشان الـ Console نفسه ميبقاش سبب البطء.
- **Circuit Breaker**: لو الـ Portal بيفشل، الـ Console يتوقف عن الضغط عليه ويقول ده بوضوح.
- **كل Call = Span** في الـ Trace الحالي، وكل Call برضو بيتحسب في Metrics الـ Console (زمن/أخطاء) فتعرف لو الـ Portal نفسه بطيء من ناحية الـ API.
- **Self-monitoring**: صفحة صحة الـ Console نفسه (Collectors شغالة؟ آخر نجاح؟ Queue؟).

---

## 15. الـ Stack

| الطبقة | الاختيار | ملاحظات |
|---|---|---|
| Backend | **FastAPI** + `httpx` (async) | Pydantic للـ Validation |
| Scheduler/Workers | **APScheduler** (بداية) أو Celery + Redis | Collectors وJobs |
| DB | **PostgreSQL** (+ TimescaleDB للـ Metrics لو الحجم كبر) | |
| Frontend | **React + TypeScript** + AG Grid + ECharts/Recharts + Cytoscape/React Flow (Graph) | |
| Live | WebSocket (Live Tail + Overview) | |
| OS Metrics | **windows_exporter** (أو node_exporter) + Agent | أسهل من كتابة Collector خاص |
| Alerts | SMTP, Teams/Slack Webhook | |
| Deploy | Docker Compose | Backend + DB + Redis + Frontend |

**ملاحظة:** مش بنستخدم Grafana/Prometheus كواجهة لأنك عايز UI واحد متكامل، لكن Prometheus ممكن يبقى مصدر Metrics لو موجود عندك.

### هيكل المشروع
```
enterprise-console/
├── docker-compose.yml
├── .env.example
├── backend/app/
│   ├── main.py  config.py
│   ├── auth/             # Portal login + break-glass
│   ├── clients/          # portal.py server.py datastore.py db.py agent.py
│   ├── collectors/       # health, latency, service_stats, logs, os, iis, db, certs, inventory
│   ├── health/           # checks per layer + scoring + dependency-aware status
│   ├── perf/             # waterfall, baselines, anomaly, verdicts, investigate
│   ├── trace/            # trace engine, step recorder, redaction, resume/rollback
│   ├── control/          # items, users, groups, services, security, snapshots
│   ├── validation/       # content rules
│   ├── logs/             # query, patterns, debug-window
│   ├── alerts/           # rules, dedupe, incidents, channels
│   ├── explorer/         # catalog + safe executor
│   ├── models/ schemas/ api/
│   └── tests/
├── agent/                # Ops Agent (Windows service, allow-list)
└── frontend/src/pages/
    ├── Overview/  Health/  Performance/  Investigate/
    ├── Content/  Dependencies/  Users/  Groups/  Services/  Infrastructure/
    ├── Security/  Logs/  Traces/  Alerts/  Explorer/  Settings/
```

---

## 16. خارطة الطريق (Roadmap)

| Phase | المحتوى | معيار القبول (Acceptance) |
|---|---|---|
| **1. الأساس** | Portal Client + Token + Trace Engine + Auth + Overview بسيط + Health Probes (Portal/Server/DS/WA/SSL) | تشوف الـ Components وحالتها، وأي Call بيتسجل كـ Trace |
| **2. Monitoring** | OS/DB Metrics + Service Stats + Logs Center + Alerts أساسية | تعرف CPU/RAM/DB وأخطاء الـ Services وتوصلك تنبيهات |
| **3. Diagnosis** | Latency Waterfall + Baselines + Service Verdicts + Investigation Timeline + Runbook | تقدر تحدد "البطء في أنهي Hop" في أقل من دقيقة |
| **4. Content** | Items Explorer + Dependencies + Validation + Sharing Matrix | تعرف Experience ← Maps ← Layers ← Services وكل Sharing |
| **5. Control** | Items/Users/Groups/Services/Security + Dry-run + Snapshot + Rollback + Bulk Traces | تنفذ أي تعديل شائع من غير Portal UI، وتشوف أي عملية وقفت فين |
| **6. Escape Hatch + Ops** | API Explorer + Ops Agent + Backup/Restart + Config Drift | مفيش حاجة تحتاج الـ Portal UI |
| **7. تحسين** | Anomaly, Incidents, Reports مجدولة, Saved Views | |

> الترتيب مقصود: **Monitoring وDiagnosis قبل Control**، لأنك طلبت الأولوية للدراية بالبطء والأخطاء.

---

## 17. أسئلة لازم نحسمها قبل البدء

1. **Windows ولا Linux؟** (بيحدد الـ Agent وطريقة جمع الـ Metrics و IIS logs).
2. **عدد الـ Machines والـ Servers**، وهل في HA (Portal HA / Server Cluster)؟
3. **Hosting Server متوحد (Federated) ولا Servers منفصلة؟** وعدد الـ Servers.
4. **أنواع الـ Data Stores المستخدمة** (Relational / Tile Cache / Spatiotemporal / Graph / Object).
5. **نوع الـ Enterprise DB** (SQL Server / PostgreSQL / Oracle) ومين بيديني Read-only account؟
6. **وجود Load Balancer / Reverse Proxy** (NGINX, F5, Azure AGW, IIS ARR)؟ وهل Logs متاحة؟
7. **الـ Authentication**: Built-in ولا SAML/OIDC/AD؟
8. **عدد الـ Items والـ Users والـ Services تقريبًا** (بيحدد الـ Intervals والـ Retention).
9. **الـ Alerts**: Email ولا Teams ولا Slack؟
10. **صلاحيات الـ Agent**: مسموح تنزّل Service على السيرفرات؟

---

## 18. حدود وملاحظات صريحة

- **الـ Endpoints والـ Metrics** المذكورة مبنية على معرفتي بالـ API العامة، لكن أسماءها وشكل الـ JSON بيتغير بين الإصدارات. **تحقق من كل واحدة على 11.4** (من صفحة `/portaladmin` و `/server/admin` وـ REST API Reference) قبل ما تبني عليها.
- **الـ Trace لطلبات المستخدمين = Correlation مش Trace حقيقي** (القسم 6.2).
- **بعض الإعدادات الحساسة** (Identity Providers، Import الشهادات، Patching، Upgrade) بتتطلب خطوات خارج الـ REST أو خطرة، فهتبقى للعرض والـ Runbook في البداية، وتتحول لتحكم كامل بعد الاختبار.
- **الحذف مبيترجعش**، والـ Console بيحميك بـ Dependencies check وتأكيد وSnapshot، لكن الـ Backup الحقيقي (webgisdr) هو شبكة الأمان الأخيرة.
- **الـ Console نفسه Component** محتاج Monitoring وBackup للـ DB بتاعه.
- يفضل **تحتفظ بـ Portal UI / Admin Directory** كخطة طوارئ (Break-glass) حتى لو مش هتستخدمهم يوميًا.
