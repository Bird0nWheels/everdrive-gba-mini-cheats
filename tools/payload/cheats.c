/* EverDrive GBA OS cheats — linked at 0x0200FC90 (boot-copied, below heap).
 * Raw cheat file is stashed at 0x02011000 (unused EWRAM before heap 0x02026000). */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef volatile u16 vu16;
typedef volatile u32 vu32;

#define THUMB(addr) ((addr) + 1)

#define fs_open    ((int (*)(const char *, int))THUMB(0x02003A04))
#define fs_close   ((int (*)(void))THUMB(0x02003A48))
#define fs_read    ((int (*)(void *, u32))THUMB(0x02003B0C))
#define fs_readto  ((int (*)(void *, u32))THUMB(0x02003A5C))
#define fs_remain  ((u32 (*)(void))THUMB(0x02003B68))
#define f_read     ((int (*)(void *, void *, u32, u32 *))THUMB(0x0200C454))
#define list_dir   ((int (*)(const char *))THUMB(0x02003B8C))
#define dir_count  ((u16 (*)(void))THUMB(0x02003D30))
#define dir_name   ((char *(*)(u16))THUMB(0x02003CEC))
#define dir_isdir  ((u8 (*)(u16))THUMB(0x02003D0C))
#define menu_show  ((void (*)(void *))THUMB(0x020041A0))

#define FIL      ((void *)0x03000080)
#define FA_READ  1
#define PSRAM    0x08000000u
#define CART_CFG (*(vu16 *)0x0300001C)
#define REG_CFG  (*(vu16 *)0x09FC0000)
#define REG_KEY  (*(vu16 *)0x09FC00B4)
#define WAITCNT  (*(vu32 *)0x04000204)

#define FILEBUF     ((u8 *)0x02011000)
#define FILEBUF_MAX 0x10000u

#define MAX_ITEMS 16

#define KIND_NONE 0
#define KIND_CHT  1
#define KIND_IPS  2
#define KIND_EDCH 3

struct menu {
    const char *title;
    const char **items;
    u8 selected;
    u8 cancel;
};

u32 g_flen;
u8 g_kind;
char g_err[24];

static int g_dry;
static u32 g_emitted;

static void enable_we(void)
{
    u16 cfg = (u16)(CART_CFG | 1 | 2 | 4);
    CART_CFG = cfg;
    REG_KEY = 0xA5;
    REG_CFG = cfg;
    WAITCNT = 0x4317;
}

static u32 norm_off(u32 off)
{
    if ((off & 0xFE000000u) == 0x08000000u)
        off &= 0x01FFFFFFu;
    return off;
}

static void write_byte(u32 off, u8 val)
{
    vu16 *p;
    u16 w;
    off = norm_off(off);
    if (off >= 0x02000000u)
        return;
    p = (vu16 *)(PSRAM + (off & ~1u));
    w = *p;
    if (off & 1)
        w = (u16)((w & 0x00FF) | ((u16)val << 8));
    else
        w = (u16)((w & 0xFF00) | val);
    *p = w;
}

static void emit(u32 off, u8 val)
{
    g_emitted++;
    if (!g_dry)
        write_byte(off, val);
}

static void emit_mem(u32 off, const u8 *src, u32 n)
{
    while (n--)
        emit(off++, *src++);
}

static void set_err(const char *s)
{
    int i = 0;
    while (s[i] && i < 23) {
        g_err[i] = s[i];
        i++;
    }
    g_err[i] = 0;
}

static void copy_name(char *dst, const char *src, int max)
{
    int i = 0;
    while (i < max - 1) {
        u8 c = (u8)src[i];
        if (!c || c == 0xFF)
            break;
        dst[i] = (char)c;
        i++;
    }
    dst[i] = 0;
}

static int cat_path(char *dst, const char *a, const char *b)
{
    int i = 0, j = 0;
    while (a[i] && i < 78)
        dst[i] = a[i], i++;
    while (b[j] && i < 78)
        dst[i++] = b[j++];
    dst[i] = 0;
    return i;
}

static int hexv(int c)
{
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    if (c >= 'a' && c <= 'f')
        return c - 'a' + 10;
    return -1;
}

static int ext_is(const char *s, const char *ext)
{
    int n = 0, e = 0;
    while (s[n])
        n++;
    while (ext[e])
        e++;
    if (n < e)
        return 0;
    s += n - e;
    while (*ext) {
        char a = *s++, b = *ext++;
        if (a >= 'A' && a <= 'Z')
            a += 32;
        if (b >= 'A' && b <= 'Z')
            b += 32;
        if (a != b)
            return 0;
    }
    return 1;
}

static int parse_ips(const u8 *p, int n)
{
    int i;
    if (n < 8 || p[0] != 'P' || p[1] != 'A' || p[2] != 'T' ||
        p[3] != 'C' || p[4] != 'H')
        return -1;
    i = 5;
    while (i + 3 <= n) {
        u32 off;
        u16 len, k;
        if (p[i] == 'E' && p[i + 1] == 'O' && p[i + 2] == 'F')
            return 0;
        if (i + 5 > n)
            return -1;
        off = ((u32)p[i] << 16) | ((u32)p[i + 1] << 8) | p[i + 2];
        len = (u16)((p[i + 3] << 8) | p[i + 4]);
        i += 5;
        if (len == 0) {
            u16 cnt;
            if (i + 3 > n)
                return -1;
            cnt = (u16)((p[i] << 8) | p[i + 1]);
            for (k = 0; k < cnt; k++)
                emit(off + k, p[i + 2]);
            i += 3;
        } else {
            if (i + len > n)
                return -1;
            emit_mem(off, p + i, len);
            i += len;
        }
    }
    return 0;
}

static int parse_edch(const u8 *p, int n)
{
    int i;
    if (n < 6 || p[0] != 'E' || p[1] != 'D' || p[2] != 'C' || p[3] != 'H')
        return -1;
    if (p[4] != 1)
        return -1;
    i = 6;
    while (i + 6 <= n) {
        u32 off;
        u16 len;
        off = (u32)p[i] | ((u32)p[i + 1] << 8) | ((u32)p[i + 2] << 16) |
              ((u32)p[i + 3] << 24);
        len = (u16)(p[i + 4] | (p[i + 5] << 8));
        i += 6;
        if (off == 0xFFFFFFFFu)
            return 0;
        if (i + len > n)
            return -1;
        emit_mem(off, p + i, len);
        i += len;
    }
    return 0;
}

static int parse_cht(const u8 *p, int n)
{
    u32 addr = 0;
    int have = 0, in_val = 0, val = 0, skip = 0, i;
    for (i = 0; i <= n; i++) {
        int c = (i < n) ? p[i] : '\n';
        if (c == '#' || c == ';') {
            skip = 1;
            continue;
        }
        if (c == '\n' || c == '\r') {
            if (!skip && in_val && have)
                emit(addr, (u8)val);
            addr = 0;
            have = 0;
            in_val = 0;
            val = 0;
            skip = 0;
            continue;
        }
        if (skip)
            continue;
        if (c == ':') {
            in_val = 1;
            val = 0;
            continue;
        }
        {
            int h = hexv(c);
            if (h < 0)
                continue;
            if (!in_val) {
                addr = (addr << 4) | (u32)h;
                have = 1;
            } else {
                val = (val << 4) | h;
            }
        }
    }
    return 0;
}

static int detect_kind(const u8 *p, int n, const char *name)
{
    if (n >= 5 && p[0] == 'P' && p[1] == 'A' && p[2] == 'T' &&
        p[3] == 'C' && p[4] == 'H')
        return KIND_IPS;
    if (n >= 4 && p[0] == 'E' && p[1] == 'D' && p[2] == 'C' && p[3] == 'H')
        return KIND_EDCH;
    if (ext_is(name, ".ips"))
        return KIND_IPS;
    if (ext_is(name, ".edch"))
        return KIND_EDCH;
    return KIND_CHT;
}

static int run_parse(const u8 *p, int n, int kind)
{
    g_emitted = 0;
    if (kind == KIND_IPS)
        return parse_ips(p, n);
    if (kind == KIND_EDCH)
        return parse_edch(p, n);
    return parse_cht(p, n);
}

static int read_open_file(u8 *dst, int cap)
{
    u32 want, br;
    int rc, got, chunk;

    want = fs_remain();
    if (want == 0 || want > (u32)cap)
        want = (u32)cap;

    rc = fs_readto(dst, want);
    if (rc == 0) {
        if (want <= (u32)cap)
            return (int)want;
    }

    rc = fs_read(dst, want);
    if (rc == 0) {
        int i;
        for (i = (int)want - 1; i >= 0; i--)
            if (dst[i])
                return i + 1;
        return (int)want;
    }

    got = 0;
    while (got < cap) {
        chunk = cap - got;
        if (chunk > 512)
            chunk = 512;
        br = 0;
        rc = f_read(FIL, dst + got, (u32)chunk, &br);
        if (rc != 0 || br == 0)
            break;
        got += (int)br;
        if (br < (u32)chunk)
            break;
    }
    if (got > 0)
        return got;
    set_err("read fail");
    return -1;
}

static int load_cheat(const char *name)
{
    static const char *pfx[] = {
        "CHEATS/",
        "/CHEATS/",
        "0:CHEATS/",
        "0:/CHEATS/",
        "",
    };
    char path[88];
    int i, n, rc, kind;

    g_flen = 0;
    g_kind = KIND_NONE;
    set_err("open fail");
    for (i = 0; i < 5; i++) {
        cat_path(path, pfx[i], name);
        fs_close();
        if (fs_open(path, FA_READ) != 0)
            continue;
        n = read_open_file(FILEBUF, (int)FILEBUF_MAX);
        fs_close();
        if (n <= 0)
            continue;
        kind = detect_kind(FILEBUF, n, name);
        g_dry = 1;
        rc = run_parse(FILEBUF, n, kind);
        if (rc != 0 || g_emitted == 0) {
            set_err(rc != 0 ? "bad fmt" : "0 patches");
            continue;
        }
        g_flen = (u32)n;
        g_kind = (u8)kind;
        return 0;
    }
    return -1;
}

static int is_cheat_name(const char *n)
{
    if (!n || !n[0] || n[0] == '.')
        return 0;
    return ext_is(n, ".ips") || ext_is(n, ".cht") || ext_is(n, ".edch");
}

int cheats_screen(void)
{
    const char *items[MAX_ITEMS + 2];
    char names[MAX_ITEMS][32];
    struct menu m;
    u16 n, i, shown;
    static const char empty[] = "(no cheats)";
    static const char title[] = "Cheats";

    g_flen = 0;
    g_kind = KIND_NONE;
    if (list_dir("CHEATS") != 0 && list_dir("CHEATS/") != 0 &&
        list_dir("/CHEATS") != 0 && list_dir("0:/CHEATS") != 0) {
        items[0] = empty;
        items[1] = 0;
        m.title = title;
        m.items = items;
        m.selected = 0;
        m.cancel = 0;
        menu_show(&m);
        return 0;
    }
    n = dir_count();
    shown = 0;
    for (i = 0; i < n && shown < MAX_ITEMS; i++) {
        char *nm;
        if (dir_isdir(i) & 0x10)
            continue;
        nm = dir_name(i);
        if (!is_cheat_name(nm))
            continue;
        copy_name(names[shown], nm, 32);
        if (!is_cheat_name(names[shown]))
            continue;
        items[shown] = names[shown];
        shown++;
    }
    if (!shown) {
        items[0] = empty;
        items[1] = 0;
        m.title = title;
        m.items = items;
        m.selected = 0;
        m.cancel = 0;
        menu_show(&m);
        return 0;
    }
    items[shown] = 0;
    m.title = title;
    m.items = items;
    m.selected = 0;
    m.cancel = 0;
    menu_show(&m);
    if (m.cancel == 0xFF)
        return 0;
    if (m.selected >= shown)
        return 0;
    if (load_cheat(names[m.selected]) != 0) {
        items[0] = g_err;
        items[1] = 0;
        m.title = title;
        m.items = items;
        m.selected = 0;
        m.cancel = 0;
        menu_show(&m);
        return 0;
    }
    return 1;
}

void apply_hook(void)
{
    if (!g_flen || g_kind == KIND_NONE)
        return;
    enable_we();
    g_dry = 0;
    run_parse(FILEBUF, (int)g_flen, g_kind);
    g_dry = 0;
    run_parse(FILEBUF, (int)g_flen, g_kind);
}
