"""MK8 Rustendo adaptation applied to a verified runtime build copy (upstream calls the service Nextendo)."""

from pathlib import Path
import re
import shutil

# A C string literal, escapes included.
LITERAL = re.compile(r'"(?:[^"\\\n]|\\.)*"')


def rebrand(runtime):
    """Upstream names the service Nextendo in everything players see (messages, menus, the browser's sign-in page);
    MK8-online plays on Rustendo. Only text inside C string literals changes: names in code, files and environment
    variables stay upstream's."""
    def text(match):
        s = match.group(0).replace('nextendo.network/account', 'rustendo.network/settings')
        return s.replace('nextendo.network', 'rustendo.network').replace('Nextendo', 'Rustendo')
    for path in runtime.rglob('*'):
        if path.suffix in ('.c', '.h', '.mm', '.cpp', '.inc') and path.is_file():
            source = path.read_text(encoding='utf-8', errors='surrogateescape')
            changed = LITERAL.sub(text, source)
            if changed != source:
                path.write_text(changed, encoding='utf-8', errors='surrogateescape')

def prepare(runtime):
    def edit(relative, old, new):
        path = runtime / relative
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError('Rustendo patch boundary changed: ' + relative)
        path.write_text(text.replace(old, new), encoding='utf-8')

    def region(relative, begin, end, replacement):
        text = (runtime / relative).read_text(encoding='utf-8')
        if text.count(begin) != 1 or text.count(end) != 1:
            raise ValueError('Rustendo patch region changed: ' + relative)
        start, stop = text.index(begin), text.index(end)
        if start >= stop:
            raise ValueError('Rustendo patch region order changed: ' + relative)
        edit(relative, text[start:stop], replacement)

    source = Path(__file__).resolve().parents[1] / 'runtime/mk8/net'
    edit('net/nextendo.h', 'bool nextendo_signed_in(void);',
         'void mk8_rustendo_load_country(void);\nvoid mk8_rustendo_country(char out[4]);\nbool nextendo_signed_in(void);')
    # HLE receives the guest's fixed C descriptor directly. The optional B buffer is separate.
    edit('services/acc.c', '        for (int i = 0; i < 2; i++) {', '''        if (net_backend() == NET_BACKEND_NEXTENDO) {
            if (!req->nc || !req->c[0].addr || req->c[0].size < 0x68) {
                resp->result = (31u << 9) | 124u;  // Account InvalidBufferSize
                return true;
            }
            if (req->nb && req->b[0].addr && req->b[0].size)
                memset((void *)(uintptr_t)req->b[0].addr, 0, req->b[0].size);
            char *base = (char *)(uintptr_t)req->c[0].addr;
            memset(base, 0, 0x68);
            mk8_rustendo_country(base + 0x20);
        } else for (int i = 0; i < 2; i++) {''')
    shutil.copyfile(source / 'social.h', runtime / 'net/mk8_social.h')
    shutil.copyfile(source / 'friend_service.h', runtime / 'services/mk8_friend_service.h')
    edit('services/friend.c', 'static uint32_t new_event(void) {',
         '#include "../net/mk8_social.h"\n#include "../net/netcfg.h"\n#include "mk8_friend_service.h"\n\n'
         'static uint32_t new_event(void) {')
    edit('services/friend.c', '    (void)s;\n    switch (req->cmd) {\n    case 0: resp->copy_handles[resp->ncopy++] = new_event(); break;  // GetCompletionEvent',
         '    (void)s;\n    if (net_backend() == NET_BACKEND_NEXTENDO && mk8_friend_request(req, resp)) return;\n'
         '    switch (req->cmd) {\n    case 0: resp->copy_handles[resp->ncopy++] = new_event(); break;  // GetCompletionEvent')
    shutil.copyfile(source / 'rustendo_ca.h', runtime / 'net/rustendo_ca.h')
    # Prepared headers participate in the host cache key, unlike .inc files.
    shutil.copyfile(source / 'social.inc', runtime / 'net/mk8_social_impl.h')
    # Rustendo's scopes: `game` gives the NEX token, `friends` the friend list.
    edit('net/nextendo.c', '#define SCOPE "identity%20game.matchmaking"',
         '#define SCOPE "identity%20game%20friends"')
    edit('net/nextendo.c', '#define DEFAULT_BASE "https://nextendo.network"',
         '#define DEFAULT_BASE "https://rustendo.network"')
    edit('net/nextendo.c', 'void nx_test_reset(void) {',
         '#include "mk8_social_impl.h"\n\nvoid nx_test_reset(void) {')
    edit('net/nextendo.c', 'static const char *api_base(void) {',
         'static bool mk8_launcher_account_only;\n'
         'void mk8_rustendo_use_account_only(void) { mk8_launcher_account_only = true; }\n\n'
         'static const char *api_base(void) {')
    edit('net/nextendo.c', '        nextendo_prepare_game_login(5000);  // (learns the user name)',
         '        if (!mk8_launcher_account_only) nextendo_prepare_game_login(5000);  // (learns the user name)')
    edit('net/nextendo.c', '#define CLIENT_ID "nxc_R-JWtJ6JrrgY"',
         '#define CLIENT_ID "mk8-online"\nextern bool mk8_rustendo_enabled(void);')  # Rustendo's built-in app
    edit('net/nextendo.c', '{"/oauth/token", "/api/oauth/token"}',
         '{"/api/oauth/token", "/oauth/token"}')
    edit('net/nextendo.c', '"%s/oauth/authorize", api_base()',
         '"%s/api/oauth/authorize", api_base()')
    edit('net/nextendo.c', 'static void random_bytes(uint8_t *out, size_t n) {',
         'static bool random_bytes(uint8_t *out, size_t n) {')
    edit('net/nextendo.c', '    if (mbedtls_ctr_drbg_seed(&d, mbedtls_entropy_func, &e, (const unsigned char *)pers, sizeof pers) ||\n        mbedtls_ctr_drbg_random(&d, out, n)) {\n        for (size_t i = 0; i < n; i++) out[i] = (uint8_t)(rand() ^ (int)time(NULL) >> (i & 7));  // (no entropy: weak)\n    }',
         '    bool ok = !mbedtls_ctr_drbg_seed(&d, mbedtls_entropy_func, &e, (const unsigned char *)pers, sizeof pers) &&\n        !mbedtls_ctr_drbg_random(&d, out, n);')
    edit('net/nextendo.c', '    mbedtls_entropy_free(&e);\n}', '    mbedtls_entropy_free(&e);\n    return ok;\n}')
    edit('net/nextendo.c', '    random_bytes(rnd, sizeof rnd);', '''    if (!mk8_rustendo_enabled() || !random_bytes(rnd, sizeof rnd)) {
        pthread_mutex_lock(&lock);
        set_state(NX_ERROR, "Enable MK8_RUSTENDO_TEST=1; secure randomness is required.");
        pthread_mutex_unlock(&lock);
        return false;
    }''')
    # Say why no game token was asked for: a sign-in refresh that used the whole budget used to fail silently (#125).
    edit('net/nextendo.c', '        left = (int)(end - now_ms());\n        if (access_ok && left > 0) {',
         '        left = (int)(end - now_ms());\n'
         '        if (!access_ok || left <= 0)\n'
         '            LOG("[nextendo] game token: not requested (%s)\\n",\n'
         '                access_ok ? "no time left after the sign-in refresh" : "the sign-in refresh failed");\n'
         '        if (access_ok && left > 0) {')
    # Tokens and signing keys must not land in a save folder or support archive.
    edit('net/token.c', '    jwt_ok = jwt_key_read() || jwt_key_make();', '    jwt_ok = jwt_key_make();')
    edit('net/token.c', '    uint8_t d[8];\n    random_bytes(d, sizeof d);',
         '    uint8_t d[8];\n    if (mbedtls_ctr_drbg_random(&jwt_drbg, d, sizeof d)) return false;')
    region('net/token.c', 'static bool jwt_key_read(void)', 'static bool jwt_key_make(void)', '')
    region('net/token.c', '    static unsigned char pem[4096];', 'static void jwt_load(void)',
           '    return true; // Test signing key stays in memory.\n}\n\n')
    edit('net/token.c', 'static void random_bytes(uint8_t *out, size_t n) {', 'static bool random_bytes(uint8_t *out, size_t n) {')
    edit('net/token.c', '    if (mbedtls_ctr_drbg_seed(&d, mbedtls_entropy_func, &e, (const unsigned char *)pers, sizeof pers) ||\n        mbedtls_ctr_drbg_random(&d, out, n)) {\n        for (size_t i = 0; i < n; i++) out[i] = (uint8_t)(rand() ^ (int)time(NULL) >> (i & 7));  // (no entropy: weak)\n    }',
         '    bool ok = !mbedtls_ctr_drbg_seed(&d, mbedtls_entropy_func, &e, (const unsigned char *)pers, sizeof pers) &&\n        !mbedtls_ctr_drbg_random(&d, out, n);')
    edit('net/token.c', '    mbedtls_entropy_free(&e);\n}', '    mbedtls_entropy_free(&e);\n    return ok;\n}')
    edit('net/token.c', '    random_bytes((uint8_t *)&nsa_id, sizeof nsa_id);\n    random_bytes(key, sizeof key);',
         '    if (!random_bytes((uint8_t *)&nsa_id, sizeof nsa_id) || !random_bytes(key, sizeof key)) return;')
    edit('net/token.c', 'static void uuid4(char out[37]) {', 'static bool uuid4(char out[37]) {')
    edit('net/token.c', '    random_bytes(b, sizeof b);', '    if (!random_bytes(b, sizeof b)) return false;')
    edit('net/token.c', 'b[12], b[13], b[14], b[15]);\n}', 'b[12], b[13], b[14], b[15]);\n    return true;\n}')
    edit('net/token.c', '    uuid4(jti);', '    if (!uuid4(jti)) return 0;')
    # Rustendo's game token already is the account service's signed ID token, which its NEX server checks as it
    # does a console's: hand it to the game unchanged instead of wrapping it in a locally signed one.
    edit('net/token.c', '    pthread_once(&jwt_once, jwt_load);\n    if (!jwt_ok) return 0;',
         '    if (tn >= cap) {\n'
         '        LOG("[token] Rustendo ID token: too long for the game\'s buffer\\n");\n'
         '        mbedtls_platform_zeroize(nex, sizeof nex);\n'
         '        return 0;\n'
         '    }\n'
         '    memcpy(out, nex, tn);\n'
         '    out[tn] = 0;\n'
         '    mbedtls_platform_zeroize(nex, sizeof nex);\n'
         '    NLOG("[token] Rustendo ID token: the game token (%zu chars)\\n", tn);\n'
         '    return tn;\n'
         '    pthread_once(&jwt_once, jwt_load);\n    if (!jwt_ok) return 0;')
    edit('net/token.c', '    random_bytes(jti, sizeof jti);', '    if (!have_key || !random_bytes(jti, sizeof jti)) return 0;')
    edit('main.c', '    plat_init();', '''    if (argc == 2 && !strcmp(argv[1], "--rustendo-auth-test")) {
        extern int mk8_rustendo_probe(bool);
        return mk8_rustendo_probe(false);
    }
    if (argc == 2 && (!strcmp(argv[1], "--rustendo-launcher-login") ||
                       !strcmp(argv[1], "--rustendo-launcher-status"))) {
        extern int mk8_rustendo_launcher_probe(bool);
        return mk8_rustendo_launcher_probe(!strcmp(argv[1], "--rustendo-launcher-login"));
    }
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--rustendo-login-play")) {
            extern int mk8_rustendo_probe(bool);
            int result = mk8_rustendo_probe(true);
            if (result) return result;
            break;
        }
    }
    plat_init();''')
    edit('ui/online_rows.mm', 'extern "C" bool online_rows_available(void) { return true; }',
         'extern "C" bool mk8_rustendo_enabled(void);\nextern "C" bool online_rows_available(void) { return mk8_rustendo_enabled(); }')
    edit('ui/online_rows.mm', '    opt_section("Online");',
         '    if (!mk8_rustendo_enabled()) return;\n    opt_heading("Rustendo");')
    edit('ui/online_rows.mm', '    if (e && *e == \'1\' && !nextendo_signed_in()) sign_in();',
         '    if (mk8_rustendo_enabled() && e && *e == \'1\' && !nextendo_signed_in()) sign_in();')
    edit('ui/online_rows.mm', '''    static char ad[400];
    snprintf(ad, sizeof ad, "%s%sSign in on nextendo.network in your browser. The game never sees your password; it "
             "keeps a sign-in token for this device.", st.state == NX_ERROR ? st.message : "",
             st.state == NX_ERROR && st.message[0] ? "\\n\\n" : "");''', '''    const auto language=mk8_menu_language();
    const char *ad=mk8_menu_text(language,"Sign in through your browser","Faça login pelo navegador","Inicia sesión en el navegador");
    if (st.state==NX_SIGNED_IN)
        ad=mk8_menu_text(language,"Your Rustendo username","Seu nome de usuário no Rustendo","Tu nombre de usuario en Rustendo");
    else if (st.state==NX_WAITING_BROWSER)
        ad=mk8_menu_text(language,"Finish signing in through your browser","Conclua o login no navegador","Completa el acceso en el navegador");
    else if (st.state==NX_ERROR && st.message[0]) ad=st.message;''')
    edit('ui/online_rows.mm', '#include "option_rows.h"', '#include "option_rows.h"\n#include "menu_language.h"')
    edit('ui/online_rows.mm', '    if (st.state == NX_SIGNED_IN &&', '''    if (st.state == NX_WAITING_BROWSER && opt_action("Cancel sign-in", "Cancel", "Close the local login listener."))
        nextendo_sign_out();
    if (st.state == NX_SIGNED_IN &&''')
    edit('net/netcfg.c', '    backend_eff = backend_booted = backend_set;', '''    extern bool mk8_rustendo_enabled(void);
    if (backend_set == NET_BACKEND_NEXTENDO && !mk8_rustendo_enabled()) backend_set = NET_BACKEND_OURS;
    backend_eff = backend_booted = backend_set;''')
    # Sensitive NEX traffic must never be included in support logs, even with debug env flags.
    edit('net/netcfg.c', 'bool net_log_data(void) { init(); return log_data_on; }',
         'bool net_log_data(void) { init(); return backend_set != NET_BACKEND_NEXTENDO && log_data_on; }')
    edit('net/netcfg.h',
         'bool net_tls_pin(uint8_t out[32]);     // NET_TRUST_PINNED: the server certificate\'s SPKI SHA-256 to require',
         'bool net_tls_pin(uint8_t out[32]);     // NET_TRUST_PINNED: the server certificate\'s SPKI SHA-256 to require\n'
         'bool net_tls_pin_for_host(const char *host, uint8_t out[32]);')
    edit('net/netcfg.c', 'static uint8_t pin[32];',
         'static uint8_t pin[32], znc_pin[32];\nstatic bool have_znc_pin;')
    edit('net/netcfg.c',
         '        if (cfg("RECOMP_NEXTENDO_TLS_PIN", "nextendo_tls_pin", v, sizeof v) && !parse_pin(v, pin))\n'
         '            LOG("[net] nextendo_tls_pin: 64 hex digits wanted (the SPKI SHA-256); using the built-in pin\\n");',
         '        if (cfg("RECOMP_NEXTENDO_TLS_PIN", "nextendo_tls_pin", v, sizeof v) && !parse_pin(v, pin))\n'
         '            LOG("[net] nextendo_tls_pin: 64 hex digits wanted (the SPKI SHA-256); using the built-in pin\\n");\n'
         '        have_znc_pin = cfg("RECOMP_RUSTENDO_ZNC_TLS_PIN", "rustendo_znc_tls_pin", v, sizeof v) && parse_pin(v, znc_pin);')
    edit('net/netcfg.c', '    memset(pin, 0, sizeof pin);',
         '    memset(pin, 0, sizeof pin);\n    memset(znc_pin, 0, sizeof znc_pin);\n    have_znc_pin = false;')
    edit('net/netcfg.c',
         'bool net_tls_pin(uint8_t out[32]) {\n    init();\n    if (trust != NET_TRUST_PINNED) return false;\n    memcpy(out, pin, 32);\n    return true;\n}',
         'bool net_tls_pin(uint8_t out[32]) {\n    init();\n    if (trust != NET_TRUST_PINNED) return false;\n    memcpy(out, pin, 32);\n    return true;\n}\n'
         'bool net_tls_pin_for_host(const char *host, uint8_t out[32]) {\n    init();\n    if (trust != NET_TRUST_PINNED) return false;\n'
         '    if (have_znc_pin && host && !strcmp(host, "api-lp1.znc.srv.nintendo.net")) {\n        memcpy(out, znc_pin, 32);\n        return true;\n    }\n'
         '    memcpy(out, pin, 32);\n    return true;\n}')
    edit('services/ssl.c', '    bool alpn_asked;', '    bool alpn_asked, require_pin;\n    uint8_t expected_pin[32];')
    edit('services/ssl.c',
         '        uint8_t pin[32];\n        if (!net_tls_pin(pin)) {',
         '        c->require_pin = true;\n        if (!net_tls_pin_for_host(c->sni, c->expected_pin)) {')
    edit('services/ssl.c',
         '    uint8_t pin[32];\n    if (net_tls_trust() == NET_TRUST_PINNED && (!net_tls_pin(pin) || !ssl_pin_check(mbedtls_ssl_get_peer_cert(&c->ssl), pin))) {',
         '    if (c->require_pin && !ssl_pin_check(mbedtls_ssl_get_peer_cert(&c->ssl), c->expected_pin)) {')
    edit('services/ssl.c', '#include "mbedtls/x509_crt.h"', '''#include "mbedtls/x509_crt.h"
#include <stdbool.h>
#include "../net/rustendo_ca.h"
static bool rustendo_uses_ca(const char *sni) {
    const char *community = getenv("MK8_RUSTENDO_COMMUNITY");
    return community && !strcmp(community, "1") && strcmp(sni, "g2b309e01-lp1.s.n.srv.nintendo.net");
}''')
    edit('services/ssl.c', '    } else if (trust == NET_TRUST_PINNED) {', '''    } else if (trust == NET_TRUST_PINNED && rustendo_uses_ca(c->sni)) {
        if (!c->sni[0] || is_ip(c->sni) ||
            mbedtls_x509_crt_parse(&c->ca, rustendo_ca_pem, sizeof rustendo_ca_pem)) return false;
        mbedtls_ssl_conf_ca_chain(&c->conf, &c->ca, NULL);
        mbedtls_ssl_conf_authmode(&c->conf, MBEDTLS_SSL_VERIFY_REQUIRED);
    } else if (trust == NET_TRUST_PINNED) {''')
    edit('services/ssl.c', '    mbedtls_ssl_set_hostname(&c->ssl, c->sni[0] && !is_ip(c->sni) ? c->sni : NULL);',
         '    if (mbedtls_ssl_set_hostname(&c->ssl, c->sni[0] && !is_ip(c->sni) ? c->sni : NULL)) return false;')
    # The game reads its NEX WebSocket one byte at a time and polls the socket before each read. TLS decrypts a whole
    # record at once, so the socket is empty while bytes wait in the TLS buffer: each poll then sat out its 100 ms
    # timeout and a 180-byte reply took 18 s. The poll now sees the bytes the TLS layer still holds.
    edit('services/bsd.h', 'int bsd_sock_wait(BsdSock *s, bool write, int timeout_ms);',
         'int bsd_sock_wait(BsdSock *s, bool write, int timeout_ms);\n'
         '// Plaintext the socket\'s TLS connection holds for the game (services/ssl.c): it counts as readable.\n'
         'void bsd_sock_set_tls_buffered(BsdSock *s, size_t n);')
    edit('services/bsd_host.c', '    uint8_t *canned;                   // the answer that stands in for the stream (NULL: the real one)',
         '    volatile size_t tls_buffered;      // decrypted bytes its TLS connection still holds\n'
         '    uint8_t *canned;                   // the answer that stands in for the stream (NULL: the real one)')
    edit('services/bsd_host.c', 'void bsd_sock_unref(BsdSock *s) {',
         'void bsd_sock_set_tls_buffered(BsdSock *s, size_t n) { s->tls_buffered = n; }\n\nvoid bsd_sock_unref(BsdSock *s) {')
    edit('services/bsd_host.c', '''        if (ss[i]) ss[i]->polls++;
''', '''        if (ss[i]) ss[i]->polls++;
        if (ss[i] && ss[i]->tls_buffered && (p[i].events & POLLIN))  // (TLS holds bytes: readable now)
            revents[i] = ev_from_host(POLLIN, events[i]), ready++;
''')
    edit('services/ssl.c', '''    if (!peek) memmove(c->peek, c->peek + n, c->npeek - n), c->npeek -= n, c->recvd += n;
''', '''    if (!peek) memmove(c->peek, c->peek + n, c->npeek - n), c->npeek -= n, c->recvd += n;
    if (c->sock) bsd_sock_set_tls_buffered(c->sock, c->npeek + mbedtls_ssl_get_bytes_avail(&c->ssl));
''')
    edit('net/netcfg.c', '        add_rule(NEXTENDO_NAT_HOST,', '''        if (getenv("MK8_RUSTENDO_COMMUNITY") && !strcmp(getenv("MK8_RUSTENDO_COMMUNITY"), "1"))
            add_rule("g2b309e01-lp1.s.n.srv.nintendo.net", nx_nat, "Rustendo MK8", true);
        add_rule(NEXTENDO_NAT_HOST,''')
    region('net/netcfg.c', '#define OPTS(nextendo_available)', '    static NetBackendOption signed_out[]', '''#define OPTS(available) { \\
        {NET_BACKEND_OURS, "ours", "Offline", "MK8 Online Play is disabled. Launcher LAN rooms use a separate transport.", true}, \\
        {NET_BACKEND_LOCAL_NEX, "local-nex", "Local test server", "Developer NEX server on the local network.", false}, \\
        {NET_BACKEND_NEXTENDO, "nextendo", "Rustendo", "Experimental MK8 4.0.1 online service. Login, lobby and racing require separate validation. Sign in below.", available}, \\
        {NET_BACKEND_OCW, "ocw", "OpenCourse World", "Not supported for MK8.", false} }
''')
