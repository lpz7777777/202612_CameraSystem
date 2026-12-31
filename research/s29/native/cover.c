/* SPDX-License-Identifier: GPL-2.0-or-later
 * Local QEMU coverage plug-in. No guest writes, reads, patches or calls.
 * Receives an allowlist of call-site labels from the host via its working directory.
 * Translation callbacks observe instruction execution, not successful completion.
 */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static struct point {
    unsigned addr;
    char label[64];
    unsigned seen;
} site[128];
static size_t count;
static unsigned total;
static unsigned char pages[4096];

static void record(unsigned cpu, void *data)
{
    struct point *p = data;
    if (cpu || total >= 4096) return;
    if (p->seen++ < 24) {
        fprintf(stderr, "[S29] %s\n", p->label);
        total++;
    } else if (p->seen == 25) {
        fprintf(stderr, "[S29] LIMIT-%s\n", p->label);
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    size_t n = qemu_plugin_tb_n_insns(tb);
    for (size_t i = 0; i < n; ++i) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        uint64_t addr = qemu_plugin_insn_vaddr(insn);
        if (addr < 0xff000000 || addr >= 0x100000000ULL || !pages[(addr >> 12) & 4095]) continue;
        for (size_t j = 0; j < count; ++j) {
            if (addr == site[j].addr)
                qemu_plugin_register_vcpu_insn_exec_cb(insn,record,QEMU_PLUGIN_CB_NO_REGS,&site[j]);
        }
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    (void)info; (void)argv;
    if (argc) return -1;
    FILE *f = fopen("points.txt", "r");
    if (!f) return -1;
    while (count < sizeof(site)/sizeof(site[0]) &&
           fscanf(f, "%x %63s", &site[count].addr, site[count].label) == 2) {
        pages[(site[count].addr >> 12) & 4095] = 1;
        count++;
    }
    int ok = count && feof(f);
    fclose(f);
    if (!ok) return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    return 0;
}
