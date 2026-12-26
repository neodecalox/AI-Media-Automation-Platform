# PRODUCTION.md | PRODUCT REQUIREMENTS DOCUMENT (PRD)

# AI Media Automation Platform
Version: 1.0
Tanggal: 26 Desember 2026
Status: Draft siap implementasi dan validasi teknis
Target pengguna dokumen: Cursor AI / software engineer / DevOps
Bahasa produk awal: Indonesia; siapkan i18n untuk Bahasa Inggris
Model: Multi-tenant SaaS, modular, BYOD + Centralized Cloud Orchestration
Format file: UTF-8 Markdown-compatible plain text. Saat memasukkan ke repository, rename menjadi production.md dan letakkan di root.

> DOKUMEN INI ADALAH SUMBER KEBUTUHAN PRODUK DAN KONTRAK IMPLEMENTASI.
> Bangun berdasarkan tahapan, bukan seluruh fitur sekaligus.
> Jika terdapat source code di repository, lakukan audit terlebih dahulu dan pertahankan bagian yang masih relevan.
> Jangan menampilkan fitur palsu, data demo sebagai data aktual, atau menandai tugas selesai bila belum lulus acceptance test.

---

## 1. Executive Summary

AI Media Automation Platform merupakan ekosistem SaaS yang menyatukan produksi media berbasis AI, pengelolaan aset digital, pipeline otomasi, pengelolaan akun melalui integrasi resmi, serta pengelolaan perangkat Android milik pengguna dalam satu control plane terpusat.

Server, GPU worker, PC gateway, dan phone bank boleh berada di lokasi fisik serta jaringan yang berbeda. Platform tidak bergantung pada LAN bersama. Docker menjadi standar packaging dan deployment; Tailscale menjadi transport jaringan privat untuk infrastruktur internal serta gateway yang ditetapkan; GitHub menjadi sumber kode, project management, CI/CD, dan container registry.

Fokus awal: membuktikan bahwa satu pengguna dapat mendaftarkan organisasi, mendaftarkan gateway BYOD, melihat status perangkat Android, menjalankan job yang diizinkan pada perangkat jarak jauh, serta memproduksi dan menyimpan satu output media dari pipeline sederhana. Setelah fondasi terbukti, aktifkan modul produk lain tanpa menduplikasi identitas, billing, aset, dan orkestrasi.

### 1.1 Tujuan bisnis

- Membangun satu fondasi backend untuk beberapa microsaas/media products.
- Menawarkan modul SaaS yang dapat diaktifkan per organisasi, dengan brand atau domain terpisah di masa depan.
- Mendukung BYOD: pelanggan menggunakan PC, perangkat Android, dan jika relevan GPU worker miliknya sendiri.
- Memisahkan control plane (orchestration) dengan execution plane (worker/gateway).
- Membuat workflow yang dapat diulang, diaudit, diukur biayanya, dan dikembangkan secara modular.
- Mengurangi pekerjaan manual pada produksi konten, pengolahan media, pengelolaan aset, serta QA perangkat.

### 1.2 Yang BUKAN target

- Tidak membangun ulang seluruh generator AI atau seluruh model foundation.
- Tidak menjadikan GitHub sebagai server runtime aplikasi, database, atau tempat menyimpan aset media.
- Tidak memberikan akses terminal jarak jauh kepada pelanggan melalui dashboard.
- Tidak menggunakan phone bank untuk spam, engagement palsu, pembuatan akun massal, penyamaran pengguna, pengambilalihan akun, penghindaran pembatasan platform, bypass CAPTCHA, atau manipulasi metrik.
- Tidak melakukan publikasi otomatis melalui bot perangkat ketika API resmi platform tidak mengizinkan tindakan tersebut.
- Tidak mengklaim semua penyedia model/API sudah tersedia sebelum adapter dan kredensialnya tervalidasi.
- Tidak menyimpan kredensial akun, private key Tailscale, API key penyedia, video pelanggan, atau database dump di GitHub.

## 2. Ruang Lingkup dan Portofolio Produk

Setiap modul adalah bounded domain yang berinteraksi dengan shared core melalui service/API yang terdokumentasi. Produk dapat dipasarkan terpisah tanpa mewajibkan customer membuat akun ulang. Seluruh modul mempunyai entitlement, namespace, usage meter, dokumentasi, dan health status.

| ID | Modul/produk | Fungsi utama | Prioritas |
|---|---|---|---|
| CORE | Platform Core | Organisasi, RBAC, billing/entitlement, files, jobs, audit | P0 |
| DEVICE | Phone Bank / BYOD Device Manager | Gateway, inventaris, status, diagnostic job, QA perangkat berizin | P0 |
| WORKFLOW | Workflow Orchestrator | Template, trigger, execution DAG, visual pipeline tahap lanjut | P0 |
| CLIP | AutoClip Video / Clipper | Upload video, analisis, segmentasi, subtitle, crop, export | P1 |
| ADS | Winning Product Ads | Product brief, storyboard, variasi kreatif, rendering iklan original | P1 |
| NEWS | Generate Video Berita | Naskah dari sumber terverifikasi, review editor, render news video | P1 |
| INFLUENCER | AI Influencer Studio | Character sheet, persona original, consistency, asset/LoRA registry | P2 |
| VIDEO | MiniMax H3 & Video Generation Hub | Adapter model video, first/last frame, scene continuity | P2 |
| ACCOUNT | YouTube / Instagram Account Manager | OAuth resmi, konten terjadwal, approval, analytics sesuai scope | P2 |
| COMMERCE | TikTok Shop / Tokopedia Account Manager | Integrasi resmi katalog/merchant, draft kreatif, pelaporan | P2 |
| ANIME | Anime Shorts Audible / Animation No-audible | Workflow ComfyUI untuk animasi dengan/ tanpa audio | P3 |
| MV | Music Video / Lipsync Studio | Timeline, original/authorized audio, lipsync berizin, rendering | P3 |
| THREE | Three.js Video Studio | Template scene original, animasi, camera path, export | P3 |
| OPS | Maintenance PC / Worker Operations | Status node, update bertanda tangan, read-only diagnostics, alerts | P3 |

P0 adalah fondasi wajib. P1 merupakan product-market validation awal. P2/P3 merupakan backlog; jangan membangun semua sekaligus. Provider adapter dibuat sebagai interface sejak P0, bukan mengimplementasikan semua provider sekaligus.

## 3. Persona, Roles, dan User Journey

### 3.1 Persona

- Owner: pemilik bisnis/organisasi, mengatur anggota dan entitlement.
- Admin: mengelola gateway, perangkat, konektor, workflow, konfigurasi organisasi.
- Creator: membuat project, unggah aset, menjalankan workflow yang diizinkan.
- Reviewer: menyetujui/revisi konten sebelum publikasi.
- Operator: mengelola device diagnostic/QA, memantau job dan worker dalam scope.
- Viewer: akses baca terhadap project dan hasil yang diizinkan.
- Platform Admin: operasional platform; akun terpisah, MFA, audited secara ketat, tidak otomatis dapat membaca aset customer.
- Service Principal: identitas non-manusia untuk gateway/worker; tidak boleh login ke dashboard manusia.

### 3.2 Journey A: customer BYOD

1. User membuat organisasi atau menerima undangan.
2. Owner membuka Device Manager > Add Gateway.
3. Platform menghasilkan enrollment token satu kali, memiliki masa berlaku pendek (default usulan 10 menit).
4. Pengguna memasang Gateway Agent pada PC di lokasi perangkat dan memberi persetujuan eksplisit pengelolaan perangkat.
5. Gateway membangun koneksi keluar (outbound) yang terenkripsi dan menyelesaikan pairing.
6. User menghubungkan perangkat Android yang dimiliki/diotorisasi melalui USB/ADB; konfirmasi debugging terjadi secara lokal.
7. Dashboard menampilkan inventaris dan status perangkat tanpa membuka port ADB ke WAN.
8. Operator memilih perangkat dan diagnostic task yang terdaftar.
9. Server menyimpan job dan mengirim lease kepada gateway sesuai organisasi serta capability.
10. Gateway menjalankan task, mengunggah log/hasil minimum, dan melaporkan status.
11. Jika koneksi terputus, job yang dapat diulang dipulihkan secara terkendali; job ambigu masuk rekonsiliasi.
12. Owner dapat revoke gateway dan device, menonaktifkan akses serta mengaudit aktivitas.

### 3.3 Journey B: produksi media

1. Creator membuat project dan mengunggah aset dengan hak penggunaan.
2. Creator memilih template (contoh AutoClip).
3. Sistem memvalidasi input, quota, estimasi usage, dan hak akses.
4. Jalankan pipeline secara asynchronous.
5. Worker mengeksekusi langkah; user melihat progres dan error yang dapat ditindaklanjuti.
6. Creator melihat preview, revisi, menyetujui, dan mengekspor media.
7. Jika ada integrasi publikasi resmi, Reviewer/Creator yang berwenang menyetujui tindakan eksternal.
8. Sistem mencatat outcome, biaya pemakaian, dan provenance aset.

## 4. Prinsip Arsitektur

- Modular monolith pada MVP; pecah menjadi microservices hanya jika terdapat kebutuhan kapasitas, isolasi, atau lifecycle deployment yang terbukti.
- Control plane tidak mengerjakan proses video berat.
- Semua kegiatan asynchronous menggunakan job ID, state machine, idempotency, lease, audit event.
- PostgreSQL merupakan source of truth untuk bisnis dan status job. Redis/Celery adalah execution/notification mechanism, bukan sumber kebenaran billing atau status final.
- Media large objects disimpan dalam object storage. Database menyimpan metadata, ownership, hash, dan referensi object.
- Semua request yang mengakses resource bisnis wajib tenant-scoped.
- Infrastruktur internal privat menggunakan Tailscale. Endpoint web publik yang diperlukan menggunakan HTTPS reverse proxy.
- Customer BYOD node outbound-only. Jangan meminta port-forward router, IP statis, atau eksposur ADB.
- Worker internal menggunakan credential berumur pendek, least privilege, dan capability registration.
- API versioning: /api/v1.
- Semua provider eksternal berada di belakang adapter.
- Gunakan konfigurasi per environment: local, staging, production.

## 5. Topologi Deployment

                     USER BROWSER / MOBILE
                               |
                        HTTPS / TLS 443
                               |
                       PUBLIC REVERSE PROXY
                         /              \
                  WEB (Next.js)       API (FastAPI)
                         \              /
                          CONTROL PLANE
                    +-----------------------+
                    | Auth & Organizations  |
                    | Workflow & Job API    |
                    | Entitlement & Usage    |
                    | Gateway Registry       |
                    | Audit/Event Service    |
                    +-----------------------+
                      |        |         |
                 PostgreSQL   Redis    Object Storage
                   private   private  private / signed URL
                      |
                  ORCHESTRATOR
                      |
           PRIVATE TAILSCALE NETWORK (operator-managed)
                 /              |               \
        CPU Worker          GPU Worker      Admin/DevOps
        Docker host         Docker host     authorized access

                  AUTHENTICATED OUTBOUND CONTROL CHANNEL
                       (private through Tailscale for
                      MVP managed gateways; per-gateway
                       HTTPS for customer-scale option)
                                |
               +----------------+----------------+
               |                                 |
      LOKASI A - ISP/LAN A               LOKASI B - ISP/LAN B
      PC Gateway + Agent                PC Gateway + Agent
      LAN/USB ADB authorized            LAN/USB ADB authorized
      Android A1...An                   Android B1...Bn
      No inbound ADB                    No inbound ADB

Tailscale adalah transport privat; tenant isolation dan authorization tetap divalidasi oleh aplikasi. Koneksi internet pada server dan gateway tetap diperlukan. Jika internet offline, UI tidak boleh mengklaim perangkat online.

### 5.1 Control plane

- Reverse proxy: Caddy atau Nginx. Default awal: Caddy.
- Frontend: Next.js + TypeScript, responsive dan accessible, REST API terketik.
- Backend: Python FastAPI + Pydantic + SQLAlchemy + Alembic.
- DB: PostgreSQL.
- Broker/cache: Redis.
- CPU processing: Celery + FFmpeg.
- Media storage: S3-compatible provider; MinIO hanya untuk development/local lab jika sesuai kebutuhan.
- Auth: OIDC-compatible identity provider atau provider managed yang dipilih. Untuk self-hosted, gunakan standar library yang matang; jangan membuat kriptografi/auth sendiri.
- Observability: structured logs, OpenTelemetry, Prometheus-style metrics; dashboard internal.
- Optional: event streaming WebSocket/SSE untuk progress; polling fallback.

### 5.2 Execution plane

1. CPU worker: FFmpeg, image utilities, metadata extraction, validation, subtitle processing.
2. GPU worker: ComfyUI/FLUX/AI inference sesuai model license, GPU memory dan capability; worker terpisah dari API.
3. Provider worker: job adapter untuk vendor API generation. Model, biaya, endpoint dan rate limit configurable.
4. Gateway worker: node BYOD untuk diagnostic/QA Android yang diotorisasi; tidak punya akses database, Redis, Docker socket, atau secret provider pelanggan lain.

Gateway runtime awal:
- Python agent dengan CLI service, WebSocket atau HTTPS long-polling, local durable queue (SQLite), retry with jitter, health monitoring.
- Linux: jalankan agent service pada host (systemd) atau Docker dengan device access minimal yang dibutuhkan. Default host service untuk menghindari privileged container.
- Windows: agent host service/Windows Task Scheduler/service wrapper dengan ADB tools dan driver perangkat yang sah. Jangan menganggap container Linux otomatis memiliki akses USB Windows.
- macOS: host agent opsional, validasi driver/node support tersendiri.
- Gateway Agent membuka koneksi dari dalam jaringan lokal ke API; tidak mendengarkan socket publik.
- ADB hanya pada host/jaringan lokal terisolasi; perangkat harus memberikan izin debugging. USB-first untuk MVP.
- Gateway melaporkan capability (OS, agent version, ADB availability, connected authorized devices, available slots).
- Mapping device berdasarkan identifier internal dan serial yang dipseudonimisasi; hindari mengumpulkan identifier permanen yang tidak perlu.
- Gateway dapat menerima hanya task type allowlist dan schema parameter masing-masing.
- Task device awal: get_health, refresh_inventory, get_device_properties_minimal, run_approved_qa_check. Tidak ada arbitrary shell, arbitrary script, remote install APK umum, credential extraction, atau akses file pribadi.
- User bisa memutuskan koneksi dari perangkat maupun dashboard.
- Agent update bersumber dari release bertanda tangan dengan checksum; ada rollback.

## 6. Stack, Konfigurasi, dan Engineering Standards

| Area | Default |
|---|---|
| Repository | Private GitHub monorepo |
| Project tracking | GitHub Issues + GitHub Projects |
| CI/CD | GitHub Actions |
| Container registry | GitHub Container Registry (GHCR) |
| Runtime | Docker Engine + Docker Compose v2 di Linux cloud host |
| Private networking | Tailscale |
| UI | Next.js, TypeScript, Tailwind CSS, komponen accessible |
| API | FastAPI, Python |
| Database | PostgreSQL + Alembic |
| Queue | Redis + Celery; gateway job dispatcher memakai DB lease |
| Storage | S3-compatible; signed upload/download |
| Media | FFmpeg/FFprobe; adapter model/license |
| Realtime | SSE atau WebSocket; fallback REST polling |
| Gateway | Python agent, SQLite spool, HTTPS/WebSocket, ADB tools |
| Test | pytest, Vitest/Testing Library, Playwright, integration tests |
| Security | TLS, RBAC, scoped JWT/service credentials, MFA, secrets management |

Pin versi dependency, container base image, dan tools. Pilih versi stabil yang kompatibel saat bootstrap, dokumentasikan keputusan dan lockfile. Jangan menebak versi model/provider. Gunakan minimal runtime base image, non-root container, resource limits, restart policy, healthcheck, dan persistent volumes pada data yang diperlukan. Gunakan Docker BuildKit untuk secret build; jangan embed token ke image.

## 7. Struktur Repository GitHub

ai-media-automation-platform/
  production.md
  README.md
  AGENTS.md
  .env.example
  .gitignore
  .github/
    workflows/
      ci.yml
      build-images.yml
      deploy-staging.yml
      deploy-production.yml
    ISSUE_TEMPLATE/
    pull_request_template.md
    CODEOWNERS
  apps/
    web/
    api/
  services/
    orchestrator/
    worker-cpu/
    worker-gpu/
    worker-provider/
  agents/
    gateway/
      cli/
      transport/
      enrollment/
      tasks/
      spool/
      installers/
      tests/
  packages/
    contracts/             # OpenAPI, JSON Schema, typed SDK generation
    ui/
    sdk/
    workflow-spec/
  infra/
    docker/
    compose/
      compose.dev.yml
      compose.staging.yml
      compose.production.yml
    tailscale/
      policy.example.json  # template; bukan secrets
      runbook.md
    reverse-proxy/
    monitoring/
  migrations/
  scripts/
    bootstrap/
    backup/
    restore/
    smoke-test/
  docs/
    architecture/
    adr/
    api/
    security/
    runbooks/
    modules/
  tests/
    integration/
    e2e/
    fixtures/

Jika workspace sudah memiliki struktur lain, buat ADR untuk pemetaan dan migrasi incremental. Jangan menghapus project/asset yang ada tanpa konfirmasi. Pastikan README mencakup local quickstart dan production runbook.

## 8. Docker dan Deployment

### 8.1 Development Compose

Service minimal:
- web, api, orchestrator, worker-cpu;
- postgres, redis;
- object storage dev atau mocked S3 adapter;
- optional GPU worker dengan Compose profile "gpu";
- gateway-simulator untuk integration test, bukan perangkat nyata;
- reverse proxy opsional saat dev.

Default compose development boleh expose web/API ke localhost. DB/Redis tidak boleh bind ke 0.0.0.0. Gunakan network internal.

### 8.2 Staging/Production Compose

Service:
- reverse-proxy (hanya 80 untuk redirect/validasi TLS jika diperlukan, dan 443 publik);
- web;
- api;
- orchestrator;
- worker-cpu;
- worker-provider bila modul diaktifkan;
- database/Redis lokal privat atau managed service (pilih berdasarkan biaya/availability);
- monitoring dan backup;
- GPU worker pada node terpisah (jika tersedia).

Wajib:
- build image dari GitHub Actions, publish GHCR dengan immutable digest dan commit tag;
- deployment menggunakan image yang telah diuji, bukan source checkout langsung;
- production database migrations dijalankan satu kali melalui release job;
- volume persisten untuk data yang self-hosted;
- secrets runtime melalui secret file/provider, bukan .env committed;
- healthcheck dan readiness;
- rollback image dengan digest sebelumnya; migration rollback/corrective migration direncanakan;
- cadangan sebelum migration berisiko;
- backup off-host terenkripsi dan restore drill.

Single-node Compose adalah pendekatan MVP, bukan jaminan high availability. Multi-node/managed DB dan load balancing dapat ditambahkan setelah kebutuhan dan anggaran diketahui.

### 8.3 Tailscale

Gunakan Tailscale pada host cloud, PC operator, managed gateway lab, dan worker privat. Pasang sedapat mungkin sebagai host-level networking; jika sidecar diperlukan, dokumentasikan grants/capabilities dan routing hanya yang diperlukan.

Policy intent:
- operator-admin -> admin endpoint yang diperlukan (API internal/SSH terotorisasi);
- gateway -> HTTPS gateway-control endpoint saja;
- cpu/gpu worker -> control API, object storage endpoint privat bila diperlukan;
- monitoring -> metrics port yang diizinkan;
- deny-by-default semua jalur yang tidak dinyatakan;
- tidak ada lateral traffic gateway-to-gateway;
- tidak memberi gateway akses PostgreSQL/Redis/API admin;
- tidak expose Docker daemon atau ADB ke tailnet;
- tidak mengaktifkan subnet router/exit node tanpa kebutuhan eksplisit;
- Tailscale identity/tag bukan pengganti token aplikasi.

Gunakan device tags khusus: tag:control, tag:worker, tag:gateway, dan role operator terpisah. Validasi sintaks grants/ACL aktual saat implementasi terhadap dokumentasi Tailscale. Tambahkan policy tests. Enrollment key harus dibatasi role/tag, reusable=false jika layak, expiry pendek, dan disimpan di secret manager; jangan pernah dikirim ke browser atau repo. Revoke node saat deprovision.

Untuk pelanggan eksternal:
- MVP lab/operator-managed: seluruh gateway terdaftar menggunakan Tailscale + identitas agent per organisasi.
- Production commercial: endpoint gateway outbound HTTPS/WSS dengan application-level identity, mTLS atau mekanisme credential rotation yang setara. Infrastruktur internal tetap berada dalam Tailscale, dan managed private gateways dapat memakai Tailscale. Jangan mewajibkan semua customer bergabung pada tailnet bersama yang memberi visibility/lateral access.
- Pilihan customer gateway Tailscale versus public authenticated control endpoint merupakan ADR yang perlu diuji sebelum scale; jangan menyediakan unrestricted shared tailnet.

## 9. Functional Requirements

### FR-CORE-01 Auth dan tenancy (P0)

- Register/login, logout, verified identity, password recovery jika applicable.
- Buat organisasi, invite/accept member, assign RBAC, suspend membership.
- Setiap resource memiliki tenant_id yang authoritative dari context authenticated, tidak dipercayai hanya dari body request.
- Query DB dan akses media wajib menegakkan tenant boundary. Gunakan RLS bila tepat sebagai defense-in-depth; uji akses lintas tenant.
- User dapat berpindah organisasi yang sah; UI menunjukkan organisasi aktif.
- MFA untuk platform admin dan tindakan berisiko. Session revocation dan token expiry.
- Access token service berbeda dari human user.
- Audit perubahan role, gateway, connector, approval, billing/usage.

### FR-CORE-02 Entitlement dan usage (P0)

- Feature flag per tenant untuk modul yang entitle.
- Trial atau plan dapat dibatasi berdasarkan job volume, media bytes, concurrent jobs, gateway count, device count.
- Catat usage actual dan estimated quantity terpisah.
- Usage ledger immutable/idempotent berdasarkan job/provider event ID.
- MVP: manual entitlement/admin provisioning dan usage dashboard; tidak menagih uang otomatis.
- P2: integrasi payment gateway/checkout hosted, invoice/webhook verified, subscription renewal, cancellation, and refunds sesuai kebijakan. Jangan simpan data kartu.
- On over-quota: reject dengan jelas atau pause sebelum eksekusi. Jangan diam-diam menimbulkan biaya berlebih.

### FR-MEDIA-01 Asset library (P0)

- Upload dengan presigned URL tenant-scoped dan expiry pendek.
- Validate file type berdasarkan content, ukuran, durasi, hash dan metadata.
- Quarantine file sampai lolos validasi. Batasi file berbahaya/malformed/archive bomb.
- Optional preview/thumbs, workspace folder/tag, provenance, rights confirmation, duration/resolution.
- Signed download scoped dan expiry; bucket/object tidak publik secara default.
- Soft delete dengan retention configurable; penghapusan permanen sesuai kebijakan dan kepemilikan.
- File yang terlampir ke active job tidak dihapus hingga job terminal dan retention terpenuhi.
- Jangan memasukkan audio/video, data pribadi, API key atau file pelanggan ke log.

### FR-DEVICE-01 Gateway enrollment (P0)

- Owner/Admin membuat enrollment request.
- Token satu kali; simpan hash, expiry, nonce, tenant, requested label.
- Agent redeem token dari PC, buat local keypair atau enroll credential melalui secure channel.
- Ikat credential dengan gateway_id, tenant_id, scopes.
- Server menolak token expired, reused, revoked, wrong tenant.
- UI menunjukkan GW ID, label, status, OS, version, timestamps.
- Heartbeat usulan 15 detik; offline setelah 60 detik tanpa heartbeat. Nilai configurable, gunakan server time.
- Revoke credential dengan immediate deny untuk request berikutnya; agent juga fail closed saat auth ditolak.
- Credential rotation/re-enrollment dan recovery process.
- Operator tidak boleh meng-enroll device/gateway di tenant lain.

### FR-DEVICE-02 Device inventory (P0)

- Agent mendeteksi status perangkat authorized/unauthorized/disconnected.
- Registry menyimpan device_id, gateway_id, tenant_id, label, capabilities, last_seen.
- Minimal metadata: OS version, model, status baterai jika tersedia, connectivity, diagnostic capability.
- Bedakan ONLINE/AVAILABLE, BUSY, OFFLINE, UNAUTHORIZED/REVOKED, UNKNOWN.
- No active access to unauthorized devices.
- Tidak membaca kontak, pesan, foto pribadi, token aplikasi, keystrokes, location, atau credential perangkat.
- UI menampilkan status dan error remediation; user dapat rename dan revoke.
- Job hanya dikirim pada device dengan izin aktif dan capability sesuai.

### FR-JOB-01 Workflow orchestration (P0)

- Job request memiliki type, tenant, initiator, inputs, output constraints, capability, priority class, idempotency key, workflow version.
- State: QUEUED, ASSIGNED, RUNNING, SUCCEEDED, FAILED, CANCELED, WAITING_RETRY, UNKNOWN, NEEDS_REVIEW.
- State transitions hanya melalui service resmi dengan compare-and-swap/version check.
- Dispatcher menggunakan DB transaction + lease + attempt record. Worker/gateway claim atomic; at most one active valid lease per target job.
- Idempotency key wajib untuk submit yang berisiko duplikat.
- Setiap attempt memiliki lease expiry, heartbeat, attempt count, fencing token.
- Worker mengirim progress 0..100; progress tidak masuk log per frame.
- Timeout dan retry policy per type; exponential backoff dengan jitter; max attempts default 3 untuk task aman.
- Requeue hanya untuk langkah repeatable. External side effect yang outcome-nya tidak pasti masuk NEEDS_REVIEW, bukan retry otomatis.
- Cancellation bersifat cooperative: requested_at, signal, confirmation; jangan mengklaim canceled sebelum ack atau resolusi.
- Persist status terminal, report reason/error category, output asset IDs, timestamps.
- Add audit event untuk submit, claim, finish, cancel, retry/review.
- Support dependency DAG: node execution, input/output edges, conditional approval gate, no cycles. P0 boleh memakai predefined JSON workflows; workflow editor visual P1.
- Per-tenant concurrency dan resource limits, fair scheduling; queued jobs tidak bisa starve indefinitely.
- CPU/GPU external-provider jobs memakai worker queues yang terisolasi sesuai capability; gateway dispatch via API, bukan direct broker.

### FR-GATEWAY-01 Secure channel and result (P0)

- Outbound connect dengan auth gateway dan TLS. Gunakan WebSocket push untuk notify jika diperlukan; long polling sebagai fallback.
- Agent claim jobs via API, verify task schema, device authorization, expiry, lease token dan local capability.
- Agent queue SQLite persist metadata attempt dan minimal result pointers; encrypt sensitive material via OS storage jika diperlukan.
- Setelah reconnect, reconcile job leases dengan server; jangan menjalankan job lease kadaluarsa.
- Validate result size/content, redact log, upload artifacts melalui signed URL.
- Agent cannot accept remote arbitrary commands, scripts, binaries, shell arguments, uploaded task plugins dari pengguna.
- Default job allowlist dibangun ke release dan diuji; per-task parameters dibatasi schema.
- Job runner menggunakan execution arguments fixed allowlist, no shell interpolation, timeout, sanitized environment, least privilege.
- Stale credential, invalid signature/lease, revocation, invalid task => reject dan audited.
- Device diagnostic action memerlukan local permission dan per-tenant authorization.

### FR-CLIP-01 AutoClip vertical slice (P1, basic rendering spike P0)

- Upload video original/authorized.
- Extract duration, preview, audio metadata.
- P0 spike: user menentukan start/end trim dan output ratio; FFmpeg render MP4, return output asset.
- P1: optional transcription provider, segment suggestion, highlight score dengan explanation, caption/subtitle editing, crop 9:16/4:5/1:1/16:9, export.
- User dapat review sebelum ekspor.
- Output dapat dilacak input asset, workflow version, tool/provider, dan parameters.
- Jika provider tidak tersedia, UI menunjukkan disabled/blocker, bukan hasil fabrikasi.

### FR-PROVIDER-01 Provider registry (P0 interface; P2 connectors)

- Model adapters implement validateInput, estimateUsage, submit, poll, cancel-if-supported, normalizeResult.
- Adapter menyatakan supported capabilities, limits, pricing version, moderation and rights requirements.
- Provider secret encrypted at rest, tenant scope bila BYOK, never returned to browser.
- Idempotency and timeout, circuit breaker, rate-limit aware retry.
- External provider callbacks harus authenticated/verified, replay-safe.
- ComfyUI private worker tidak boleh expose API publik tanpa gateway control dan auth.
- Workflow JSON user input divalidasi; tidak mengizinkan arbitrary custom node/code execution pada worker shared.
- Model/LoRA asset: origin, license/consent, hash, version, scope, storage location. Isolate customer models.
- MiniMax H3 dan provider lain bersifat configurable; gunakan API/model yang resmi tersedia dan telah diuji. Jangan menebak endpoint, nama model, atau harga.
- Jika provider mengizinkan API cancellation, implement; jika tidak, jelaskan status dan usage actual.

### FR-ADS-01 Winning Product Ads (P1)

- Product brief, target audience umum, product images, claim evidence, brand rules.
- Create storyboard and creative variants, scene layout, aspect ratio, platform-specific export.
- Preview and human approval. Product claims tidak boleh dibuat tanpa input/evidence; hindari deceptive claims.
- Pricing/commerce information editable and timestamped.
- Export draft ready for platform upload; publikasi melalui connector resmi jika tersedia.

### FR-NEWS-01 Generate Video Berita (P1)

- Input verified reference URLs/text, date, editorial brief, citations and claim check.
- Generate draft script, shot list, captions, source attribution, output rendering.
- Editor validates names, dates, numbers, and sourcing before publication.
- Distinguish editorial draft, verified source, AI-generated visual, and actual footage.
- Tidak membuat narasumber, tanggal, kutipan, statistik atau kejadian fiktif sebagai fakta. Unverified claims flagged.
- Gunakan assets yang authorized/licensed, hindari copyrighted music tanpa hak.

### FR-ACCOUNT-01 Official account integration (P2)

- YouTube/Instagram/commerce accounts linked via official OAuth/API as supported by each platform.
- Store encrypted token with minimal scopes and revocation; never collect platform password.
- Scheduling: draft, approval, scheduled, publishing, published, failed, needs_review.
- Use official API, rate limits, publishing permissions, platform terms; connector disabled if permission missing.
- Link revocation and account disconnect.
- No mass-account creation, automated likes/follows/comments, fake metrics, device impersonation or account restriction evasion.
- Jika official API tidak mengizinkan operasi, sediakan export dan manual publication workflow, bukan automated device workaround.

### FR-CREATIVE-01 AI Influencer, video, animation, MV, Three.js (P2/P3)

- Workspace per project, original character/asset registry, reference sets, shot manifest, versioning/approval.
- Rights clearance for images, voice, likeness and music. Consent recorded where required; generated character must not impersonate a real person without rights.
- LoRA registry and training jobs only on authorized dataset and supported license.
- Scene continuity: stable character ID, reference image IDs, model/version, seed where supported, first/last frame; record requested and actual metadata.
- ComfyUI preset pipeline: model manifests, dependencies, resource estimates, validation, isolated worker.
- MV uses only authorized/original/public-domain music as applicable; no missing protected music reconstruction.
- Three.js: template scene, imported assets with license, renderer sandbox, deterministic timeline and export.
- Human preview and approval before publishing.

## 10. Data Model (Logical)

All tenant-owned tables use tenant_id, created_at, updated_at as appropriate; UUID IDs. Use timestamptz UTC in backend; UI renders user timezone. Use unique constraints and foreign keys with tenant consistency, not just app-side filtering.

- users(id, identity_subject, email, status)
- tenants(id, name, slug, status, timezone)
- memberships(tenant_id, user_id, role, status) unique(tenant_id,user_id)
- invitations(id, tenant_id, role, email, token_hash, expires_at, accepted_at)
- plans(id, name, config_json)
- tenant_entitlements(tenant_id, module, quota_config, enabled)
- projects(id, tenant_id, title, module, status, created_by)
- assets(id, tenant_id, project_id, object_key, sha256, mime_type, bytes, status, rights_json, source_json)
- workflows(id, tenant_id nullable only for platform templates, module, name, active_version_id)
- workflow_versions(id, workflow_id, version, schema_json, created_by, immutable_at)
- workflow_runs(id, tenant_id, project_id, workflow_version_id, state, created_by)
- jobs(id, tenant_id, run_id, type, target_kind, target_id, state, priority, payload_json, idempotency_key, version, not_before, cancel_requested_at)
- job_attempts(id, tenant_id, job_id, attempt_no, executor_id, fencing_token, lease_until, state, started_at, finished_at, error_code)
- job_events(id, tenant_id, job_id, event_type, progress, safe_payload_json, created_at)
- job_outputs(job_id, asset_id, tenant_id, output_role)
- gateway_enrollments(id, tenant_id, token_hash, expires_at, used_at, revoked_at)
- gateways(id, tenant_id, label, identity_id, status, last_seen, agent_version, capabilities_json)
- gateway_credentials(id, gateway_id, public_key_or_token_hash, expires_at, revoked_at)
- devices(id, tenant_id, gateway_id, device_identifier_hash, label, capabilities_json, status, last_seen, authorized_at, revoked_at)
- workers(id, tenant_id nullable for shared platform worker, type, capabilities_json, status, last_seen)
- connectors(id, tenant_id, provider, account_ref, scopes_json, secret_ref, status)
- provider_requests(id, tenant_id, job_id, provider, model, external_job_id, idempotency_key, state)
- approval_requests(id, tenant_id, run_id, status, reviewer_id, decided_at)
- usage_events(id, tenant_id, job_id, metric, quantity, source_event_id, created_at) unique(tenant_id,source_event_id,metric)
- subscriptions(id, tenant_id, plan_id, external_ref, state) P2
- audit_events(id, tenant_id nullable for platform events, actor_id, action, target_type, target_id, safe_metadata_json, created_at)
- outbox_events(id, tenant_id, event_type, payload_json, processed_at, attempt_count)

Index tenant_id + time/state for common queries. Job tables index state/not_before and lease_until. Never place raw provider tokens in arbitrary JSON.

## 11. API Contract (minimum)

Standard envelope for errors:
{ "error": { "code": "MACHINE_READABLE", "message": "human message", "request_id": "uuid", "details": {} } }

REST (human user routes require org context + RBAC):
GET    /api/v1/me
GET    /api/v1/organizations
POST   /api/v1/organizations
GET    /api/v1/organizations/{org_id}/members
POST   /api/v1/organizations/{org_id}/invitations
GET    /api/v1/modules
GET    /api/v1/projects
POST   /api/v1/projects
POST   /api/v1/assets/uploads
POST   /api/v1/assets/{id}/complete
GET    /api/v1/assets
GET    /api/v1/assets/{id}/download-url
DELETE /api/v1/assets/{id}
GET    /api/v1/workflows
POST   /api/v1/workflow-runs
GET    /api/v1/workflow-runs/{id}
POST   /api/v1/jobs
GET    /api/v1/jobs
GET    /api/v1/jobs/{id}
POST   /api/v1/jobs/{id}/cancel
POST   /api/v1/jobs/{id}/retry
GET    /api/v1/jobs/{id}/events
POST   /api/v1/gateway-enrollments
GET    /api/v1/gateways
POST   /api/v1/gateways/{id}/revoke
GET    /api/v1/gateways/{id}/devices
GET    /api/v1/devices
POST   /api/v1/devices/{id}/revoke
GET    /api/v1/usage
GET    /api/v1/audit-events
GET    /healthz
GET    /readyz

Agent (service identity only; separate scope and rate limits):
POST   /api/v1/agent/enroll
POST   /api/v1/agent/heartbeat
POST   /api/v1/agent/inventory
POST   /api/v1/agent/jobs/claim
POST   /api/v1/agent/jobs/{id}/lease
POST   /api/v1/agent/jobs/{id}/progress
POST   /api/v1/agent/jobs/{id}/complete
POST   /api/v1/agent/jobs/{id}/fail
POST   /api/v1/agent/reconcile
POST   /api/v1/agent/credential/rotate

Optional WSS channel: /api/v1/agent/stream (job-available notifications only; auth header/handshake, not secrets in URL). All authoritative claim/progress/finalize operations through validated API. Return 401 unauthenticated, 403 unauthorized, 404 for inaccessible tenant resource where appropriate, 409 conflict/lease, 422 invalid schema, 429 limits. No internal stack traces to client.

Define schemas using OpenAPI and generate typed client. The API route convention above may be refined by ADR but semantics/security must remain.

Sample task submission:
{
  "type": "device.get_health",
  "target_kind": "device",
  "target_id": "<authorized-device-uuid>",
  "payload": {},
  "idempotency_key": "<client-generated-uuid>"
}

Sample health result:
{
  "job_id": "<job-uuid>",
  "attempt_id": "<attempt-uuid>",
  "state": "SUCCEEDED",
  "result": {
    "device_status": "AVAILABLE",
    "battery_percent": 82
  }
}

Do not hardcode sample telemetry or fabricated outputs in production.

## 12. Frontend UX

Professional, neutral visual design; dark/light theme; responsive desktop dashboard; explicit empty/loading/error states; keyboard accessible.

Navigation:
- Overview
- Projects
- Media Studio (enabled modules)
- Workflows & Jobs
- Asset Library
- Device Manager (Gateways, Devices, Diagnostic Jobs)
- Account Connections (P2)
- Usage & Plans
- Organization & Members
- Settings
- Admin Operations (separate role, no cross-tenant content exposure by default)

MVP Overview cards:
- Online/total gateways
- Authorized available devices
- Active and queued jobs
- Completed/failed jobs for selected period
- Recent project outputs
- Usage and quota

Device Manager screen:
- table with gateway label, status, version, last heartbeat, connected authorized devices;
- add-gateway wizard with install steps, enrollment code, expiry, pairing confirmation;
- device table and capability/status;
- diagnostic job modal, job history, timeout/error, revoke action confirmation.

Job detail:
- state, attempt, created/start/finish times, progress, inputs, outputs, safe logs, retry/cancel availability.
- NEEDS_REVIEW explicitly means outcome uncertain and requires operator.
- No fake real-time metrics. Initial UI may use loading skeleton, never demo values masquerading as live data.

Media:
- Create project, upload, choose workflow, validate, preview, run, monitor, export.
- For P0, basic trim/render UI is enough.

## 13. Security, Privacy, Safety, and Compliance (Non-negotiable)

Threat model:
- cross-tenant access, insecure object URLs, token replay, malicious gateway, stolen enrollment token;
- arbitrary code execution through ADB/FFmpeg/model workflow, poisoned provider webhook;
- media upload attacks, secrets leakage, supply-chain compromise, misuse of publishing actions.

Controls:
1. Enforce object-level authorization at every resource API; tenant checks server-side.
2. Use least privilege, separate identities for deployment/worker/gateway/human users.
3. TLS end-to-end across network boundaries; Tailscale as extra private transport, not sole auth.
4. Secure token lifecycle and OS credential store on BYOD; redaction of secrets and sensitive fields.
5. Database and Redis private; no public ADB, Docker socket, ComfyUI admin, or SSH passwords.
6. Strict JSON Schema for tasks and workflow. No eval, user shell, arbitrary execution, untrusted custom nodes.
7. Workers process untrusted files isolated with resource/time/storage limits; no unnecessary outbound networking.
8. Use provider allowlists and limit SSRF risks in URL ingestion; deny internal metadata/control targets from untrusted URLs.
9. Media rights/consent metadata and review gates; accessible mechanisms to report abuse and revoke device access.
10. Rate limits per tenant/principal/IP and budget caps; protect infrastructure against abuse.
11. Signed provider webhooks, deduplication, timestamp/replay checks.
12. SBOM, dependency scanning, secret scanning, signed/checksummed release artifacts.
13. Audit logs including actor, action, object, result; protect logs from tampering and sensitive data.
14. Customer data deletion/export flows and adjustable retention. Proposed defaults: operational logs 30 days, audit 180 days, media per plan/customer policy. Validate against legal/business requirements before launch.
15. Evaluate applicable privacy law (including Indonesian personal data protection), platform terms, and hosting/data transfer requirements with qualified counsel before public commercial launch.
16. API/service consent scope must match actual device action. Device management is for owned/authorized devices and QA/diagnostics, not platform manipulation.
17. During incident: suspend affected token/gateway, preserve necessary logs, revoke credentials, investigate, notify authorized owners as required.
18. Never commit secrets or production personal data to GitHub; never use customer data in public demos/tests.

## 14. Non-functional Requirements and SLO Targets

These are proposed design targets, not measured guarantees:
- API simple metadata requests: p95 <= 500 ms during baseline pilot load, excluding external provider calls.
- Device online status stale detection <= 60 sec according to heartbeat config.
- Job status updates visible within target 5 sec with active connection; offline status clearly shown.
- Target P0 pilot: 10 organizations in staging test, 3 gateways per org, 10 simulated devices per gateway; real lab starts with at least 2 gateways on distinct networks.
- Job queue durable across API restart. Worker/gateway restart should reconcile lease and results without duplicate accepted completion.
- A single failed device/provider job must not crash API or affect other tenants.
- Initial API uptime target 99.5% during pilot; single-node architecture has known failure domain. Public SLA must not be promised before measured redundancy/monitoring.
- Proposed RPO <= 24h daily backup, RTO <= 4h for MVP; prove via actual restore drill.
- CPU, RAM, GPU VRAM, disk and queue depth monitored. Autoscaling later.
- File size and duration limits explicit/configurable; default dev: 500 MB and 30 minutes per asset. Increase only after cost/load validation.
- Accessibility target: keyboard paths, contrast, labels, focus state, responsive layouts.
- Include timeout/error codes and runbooks for top failure modes.
- Store times in UTC; display in user timezone.

## 15. Observability and Operational Runbook

Metrics:
- API RPS, latency, 4xx/5xx by endpoint, auth failures;
- DB connection usage, Redis memory, disk capacity, object storage usage;
- job queue depth, age, throughput, failed attempts, lease expiries, stale tasks;
- gateway connection count, last heartbeat, version distribution, online devices;
- CPU/GPU utilization, VRAM, worker capability and saturation;
- provider request rate, latency, failures, quota, usage actual;
- billing/usage discrepancy count and tenant quota rejections.

Logs: JSON structured, request_id, tenant_id where safe, job_id, worker/gateway_id, error code. Avoid content/body, media bytes, tokens, PII. Centralized log access restricted.

Runbooks required:
- gateway offline / unauthorized device / certificate expiration;
- stuck job, duplicate attempt, ambiguous provider side effect;
- restore DB, restore object storage references, rollback deployment;
- rotate secrets, revoke gateway/token, Tailscale node removal;
- out-of-disk, Redis restart, service crash, GPU OOM;
- security incident response and customer offboarding.

## 16. GitHub Cloud Workflow

GitHub organizational setup (placeholder until owner chooses organization/repo):
- Repository: ai-media-automation-platform, PRIVATE.
- GitHub Projects: "AI Media Automation Platform".
- Columns: Backlog, Ready, In Progress, Review, QA/Staging, Done, Blocked.
- Fields: Module, Priority (P0-P3), Effort, Milestone, Dependency, Acceptance Criteria, Risk.
- Issues map to FR IDs; PR must reference issue and explain test evidence.
- Branch: main protected, short feature branches feat/<issue>-<slug>, fix/<issue>-<slug>.
- Require PR review and CI checks. No force push to main.
- Environments: development, staging, production; production deployment gated by required approval if available with repository plan.
- Use OIDC/cloud role or scoped deployment credential; GHCR image read credentials minimum privileges.
- GitHub Actions must not run arbitrary untrusted PR workflows with production secrets.
- Build once, promote same immutable image digest from staging to production.
- Release tags semver + release notes, container checksums/SBOM, agent signature/checksum and compatibility manifest.

CI pipeline:
1. lint/format/typecheck;
2. unit tests;
3. build affected services;
4. compose integration tests with ephemeral DB/Redis and gateway simulator;
5. migration test against new database and previous supported schema;
6. tenant isolation/security tests;
7. dependency/container/secret scan;
8. E2E smoke test;
9. publish immutable images to GHCR only from trusted release/main workflows;
10. deploy staging and run smoke;
11. manual production approval, backup/migration/deploy, verify and rollback if required.

GitHub Projects is planning/tracking; GitHub does not replace cloud host runtime. No actual GitHub repo, tailnet, provider account, or Docker server is provisioned by this PRD.

## 17. Test Plan and Acceptance Criteria (Mandatory)

### P0 Core

- AC-01: fresh clone + documented config can run local Compose stack, all required services healthy.
- AC-02: sign in; create tenant A/B; user A cannot read/update/delete B resources via API, direct IDs, asset URLs or job endpoints.
- AC-03: role restrictions tested for owner/admin/creator/viewer/operator and agent identities.
- AC-04: upload valid small original video, validate, create project, save asset metadata and download through expiring signed URL.
- AC-05: submit trim/render job, see status transitions, complete output, preview/export. Actual FFmpeg processing, not placeholder.
- AC-06: if media invalid or over quota, reject with understandable error and no worker execution.
- AC-07: re-submit same idempotency key returns same job semantics; concurrent conflicting claim only creates one accepted active lease.
- AC-08: restart API/worker mid-job; recover/reconcile; no duplicate final result or usage ledger event.
- AC-09: cancel queued and running jobs; correct state and UI; no false cancellation claim.
- AC-10: unit/integration/E2E pass and secure CI builds container images.

### P0 Gateway/BYOD network

- AC-11: deploy staging control plane on Network S. Connect gateway on Network A via authorized Tailscale/private channel. No LAN overlap requirement.
- AC-12: connect second gateway on Network B or different ISP/mobile hotspot; both heartbeat and scoped inventory visible.
- AC-13: pair real authorized Android over USB at remote gateway (minimum 1 real device for lab); dashboard accurately shows online/unauthorized states.
- AC-14: submit get_health diagnostic from dashboard to remote device; actual result received. Record request/job IDs and network topology test evidence, redact sensitive info.
- AC-15: disconnect gateway internet, verify offline after configured threshold; queue job and reconnect with bounded recovery/lease reconciliation.
- AC-16: revoke gateway; gateway cannot claim new jobs, access control API denied, remove tailnet access as appropriate. Device unavailable.
- AC-17: expired/reused enrollment token denied, and cross-tenant gateway/device/job IDs rejected.
- AC-18: malicious non-allowlisted task, unsafe parameters, unauthorized device, expired lease rejected.
- AC-19: network negative tests: PostgreSQL/Redis/ADB/Docker socket unreachable from unrelated node/gateway; no gateway-to-gateway traffic.
- AC-20: gateway simulator tests run without real device; production readiness additionally requires AC-11 through AC-19 real/network validation where applicable.

### Ops and launch

- AC-21: staging deployment automated from approved image; logs show digest and version.
- AC-22: test DB/object backup and actual restore; verify job history/asset references.
- AC-23: rotate gateway credential and deployment secrets with documented runbook.
- AC-24: verify audit logs, quota ledger and ownership scoping.
- AC-25: actual browser E2E tested for dashboard empty/loading/error/normal states.
- AC-26: run basic pilot load and record measured API p95, queue age, worker use; document gap versus SLO.

Definition of Done:
- code review completed; tests pass with evidence;
- docs and env example updated, migrations safe;
- no committed secrets, broken links, mock data presented as real;
- acceptance criteria traced to issue/PR;
- accessibility and authorization reviewed;
- staging validation passed and known limitations listed.

## 18. Implementation Roadmap / Initial GitHub Backlog

Each phase is a gate. Do not start broad features before critical predecessor requirements pass. Parallelize only independent tasks. Calendar estimates are intentionally not guaranteed before team, hardware and provider availability are known.

Milestone M0 — Architecture and bootstrap
- P0-001: audit repository, create ADRs, baseline version/lockfiles.
- P0-002: scaffold web/API/contracts, Docker Compose dev, health/readiness.
- P0-003: secrets/environment conventions, private network and baseline security.
- P0-004: GitHub repository conventions, Projects backlog, CI checks (create configs locally if not authenticated).
Exit: fresh clone quickstart works; lint/test/build green.

Milestone M1 — SaaS core
- P0-005: identity/auth, tenant memberships, permissions.
- P0-006: DB migrations, assets signed upload/download, object validation.
- P0-007: audit and usage/entitlement.
- P0-008: dashboard shell and project list.
Exit: AC-02/03/04/06 pass.

Milestone M2 — Orchestration
- P0-009: job state machine, transaction/outbox, dispatcher, lease/fencing.
- P0-010: worker-cpu and actual FFmpeg trim/render.
- P0-011: workflow templates and job timeline/progress UI.
- P0-012: cancellation/retry/usage deduplication.
Exit: AC-05/07/08/09 pass.

Milestone M3 — BYOD / Phone Bank (highest strategic infrastructure milestone)
- P0-013: agent enrollment, credential rotation, gateway simulator.
- P0-014: agent runtime, heartbeat, inventory, local ADB device detection.
- P0-015: dispatcher claim API, allowlisted diagnostic action, result integration.
- P0-016: Device Manager UI, revoke and error handling.
- P0-017: Tailscale policy config + test with networks A/B and real Android.
- P0-018: offline/reconnect and adversarial boundary tests.
Exit: AC-11 through AC-20 pass for real pilot scope; no direct public ADB.

Milestone M4 — Production pilot
- P0-019: GHCR images, CI/CD, staging, deployment approvals.
- P0-020: monitoring, backups, restore drill, incident runbooks.
- P0-021: pilot security/load/accessibility review.
Exit: AC-21 through AC-26 pass, remaining risk register approved.

Milestone M5 — Initial monetizable product modules (P1)
- P1-001: AutoClip product workflow and subtitle editing.
- P1-002: Winning Product Ads creative workflow.
- P1-003: Generate Video Berita with editorial review.
- P1-004: workflow/template gallery and measured usage.
Exit: at least one complete product workflow with real user feedback, cost metrics and stable error handling.

Milestone M6 — Commercial scale (P2/P3)
- Subscription/payment after pricing validated; customer onboarding and self-service.
- AI Influencer/LoRA and MiniMax/video adapters on verified providers.
- Official account/merchant integrations; approval and analytics.
- Anime, animation, MV, Three.js modules; tooling/operations expansion.
- Evaluate queue scaling, managed DB, GPU pool, region/availability based on measured workload.

## 19. Risks and Decisions

| Risk | Mitigation |
|---|---|
| Phone bank and server different networks/NAT | Outbound agent, Tailscale managed nodes, offline reconciliation |
| Tailscale node/shared-tailnet isolation | Deny-by-default policy, no lateral paths, scoped app auth, customer-scale endpoint |
| Host USB/ADB compatibility | Host agent on supported OS, device authorization, native driver validation |
| Job duplicated after reconnect | Leases/fencing, idempotency, durable records, ambiguous-result review |
| GPU cost/availability | Capability/queue, quota, BYO worker option, provider fallback only with customer consent |
| Provider changes/rate limits | Adapter, configurable capabilities, official API, documented errors |
| Cross-tenant exposure | Tenant scoped DB/API, signed URLs, automated negative tests |
| Untrusted assets/workflows | Quarantine, limits, sandbox isolation, allowlisted tasks |
| Single-node failure | Off-host backup, restore exercise, eventual HA |
| Platform policy changes | Official APIs, human approval, manual export fallback |
| Product scope creep | P0 gates, one vertical slice at a time, modular entitlement |
| Sensitive content/data | Minimal collection, retention, permission and rights policy |

Open decisions requiring user/owner confirmation before production deployment:
- cloud host/provider, region, domain, DNS ownership and budget;
- GitHub organization/repo access, permissions, registry/plan;
- Tailscale account/tailnet and operator versus customer topology;
- gateway OS (Windows/Linux/macOS), Android versions/models and real device count;
- GPU worker hardware/availability and model/provider credentials;
- identity provider, payment provider, storage backend;
- pilot modules/order, pricing/quota/retention policy, compliance review.

Default design choices are proposals: monorepo, Next.js/FastAPI/PostgreSQL/Redis/Celery, Linux Compose production host, host-based gateway agent, Caddy, first vertical slice FFmpeg trim. They are not user-confirmed infrastructure details.

## 20. Instructions for Cursor AI

You are implementing this specification inside the owner-controlled repository.

STEP 0 — READ AND PLAN
- Read production.md (this file, renamed) and any existing AGENTS.md, README, code, docker files, migrations.
- Inspect actual repo tree and git status. Determine whether starting from empty repo or extending previous work.
- Create docs/implementation-plan.md with task list mapped to FR/AC and dependencies. Create docs/adr/0001-architecture.md with decisions and uncertainties.
- Don't provision paid services, push secrets, or make a public deployment without owner authorization.
- If authenticated GitHub access is unavailable, provide local issue manifest/checklist and workflow files instead of falsely claiming repo/project creation.

STEP 1 — SCAFFOLD THE MINIMUM
- Implement Compose dev and core services with .env.example placeholders only.
- Create real /healthz and /readyz. Add bootstrap and migration commands.
- Validate docker compose config and startup. Run lint/unit tests. Record commands/results.
- No external AI keys required for P0 local tests; use real FFmpeg and a synthetic/self-created test asset, not dummy AI output.

STEP 2 — IMPLEMENT M1, THEN M2
- Tenant isolation first. Authentication, RBAC, asset signed uploads, audit, quotas.
- Implement durable job orchestration, real worker and FFmpeg vertical slice.
- Make UI functional and visible, with API contracts and error handling.
- Add tests before moving to gateway. Do not skip cross-tenant negative tests.

STEP 3 — IMPLEMENT M3
- Start with gateway simulator; implement agent enrollment, heartbeats, inventory, claims, leases, allowlisted tasks.
- Add real host gateway agent and documented installation for first supported OS.
- Use Tailscale in staging managed deployment after user provides legitimate tailnet access.
- Test phone bank/agent on a network distinct from cloud server, then test second network.
- Do not expose ADB/TCP outside the local device-management environment.
- Real device test requires owner-authorized device access. Mark blocked until it is available; no fabricated screenshots/results.

STEP 4 — IMPLEMENT PRODUCTION READINESS
- GitHub Actions, GHCR, staging, backup/recovery, alerts, security checks, CI gates.
- Set up GitHub Project only if owner access/authorization exists.
- Prepare deployment instructions with variables, prerequisites, verification, rollback, and cost-bearing resources flagged.
- Production deployment only after required approvals and readiness checks.

STEP 5 — ADD MODULES
- Enable P1 modules one at a time behind feature flags.
- Provider connectors require actual official docs, credentials, tested capability, and confirmed usage costs.
- P2/P3 remain backlog until P1 validation.

WORK RULES
- Use tests to prove correctness; list exactly what ran and output status.
- Keep changes scoped and commit-ready. Use conventional commits. Avoid unrelated modifications.
- On failure: report error, locate root cause, fix and rerun. Do not suppress failing checks to report success.
- On each iteration update implementation-plan.md and README as applicable, with accepted FR/AC, blockers, risks, next action.
- If any user instruction conflicts with security boundary, device consent, privacy, provider terms, or data integrity, explain limitation and propose allowed implementation.
- Do not invent GitHub URL, IP address, API credentials, domain, provider availability, production cost, or actual connected device counts.

FIRST DELIVERABLE EXPECTED FROM CURSOR AI
1. Repository audit and proposed architecture ADR.
2. Working Docker Compose dev environment.
3. Minimal real web dashboard + FastAPI health and database migration.
4. CI workflow, .env.example, README quickstart.
5. Tests with actual pass/fail results.
6. A clear implementation backlog showing M1/M2/M3 dependencies.
7. Owner questions required for next phase (tailnet, cloud, OS, devices, GitHub repo).

Initial code must not claim production readiness. Production-ready means the relevant acceptance gates have been demonstrated, including network separation, real BYOD diagnostics, security isolation and restore testing.

END OF DOCUMENT.