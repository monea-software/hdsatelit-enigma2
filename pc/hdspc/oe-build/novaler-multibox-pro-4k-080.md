# Novaler Multibox 4K PRO si Multibox 4K: pregatire 0.8.0 A5

MBX0412A, 04.12.2026. **Imagini neconstruite la scrierea acestui fisier, fara publicare.**

Ramura `mbx0412a-strat` pleaca din `mbx0312a-strat` (e6818a27b, Multibox 4K SE), iar imaginea din ramura `mbx0412a`
pleaca din `mbx0312a` (137402275). Acelasi drum ca la SE (`novaler-multiboxse-080.md`), pentru celelalte doua placi
Novaler pe Hi3798MV200 din meta-maxytec.

| Cheie constructie | MACHINE | MACHINEBUILD / public | Dosar | Arhiva normala |
|---|---|---|---|---|
| `multiboxpro` | multiboxpro | novaler4kpro | builds/hds070/multiboxpro | `hdsatelit-0.8.0-novaler4kpro-<data>_multi.zip` |
| `multibox` | multibox | novaler4k | builds/hds070/multibox | `hdsatelit-0.8.0-novaler4k-<data>_multi.zip` |

## Ce s-a adaugat

- Profilele `hdsatelit-modele/novaler4kpro` si `novaler4k`: `familie=broadcom`, adica citirea placii din chipset si
  cmdline cand `/proc/msp/sys` lipseste (FR15, chaban: Multibox fara msp). `confirmat=nu` ramane.
- Imaginea: `mtdrootfs=mmcblk0p23` pentru novaler4kpro si novaler4k in datele comune TV/web (era p20 = linuxkernel2).
- Catalogul vendor din surse fixate: `files/hds-vendor/novaler4kpro.json` si `novaler4k.json`, cate 6 pachete si 87 de
  randuri, facute cu `pregateste-vendor-multiboxse.py --model <model>` (main) din arhivele OEM ale retetelor
  OE-Alliance 87fb81188, cu sumele SHA256 din retete: multiboxpro-bootargs-20221130 `4317a5d3`, multiboxpro-drivers
  4.4.35-20221213 `dd245956`, multibox-bootargs-20221130 `c40e6de8`, multibox-drivers 4.4.35-20221213 `d133457f`;
  restul (libs, Mali, tntfs, firmware) comun cu SE. Radacina, manifestul si pkgdata nu sunt citite. `ready=true`
  inseamna referinta de surse revizuita; prima constructie trece obligatoriu poarta vendor si `--acoperire`.
- `HDS_VENDOR_PACHETE_INCHISE[novaler4kpro]` si `[novaler4k]` in `hdsatelit-image.bb`. Clasele si programele portilor
  smoke/vendor sunt neschimbate.

## Comanda

```bash
HDS_VERSIUNE_IMAGINE=0.8.0 HDS_PRAG_D=12 HDS_FA_DESPRINS=1 \
bash <oe-build>/fa-imagine-070-model.sh multiboxpro <SHA_STRAT_MBX0412A> <SHA_IMAGINE_MBX0412A> mbx0412a
# apoi la fel cu multibox
```

Fara `HDS_IMAGINE_REPO`: depozitul principal al imaginii are ramura. Dupa constructie: smoke/vendor si acoperirea
reale, verifica-model-airdigital pe modelul public, continutul si sumele arhivei. Prima pornire, tunerele, IR,
afisajul PRO, HDMI/sunet, standby si sloturile se dovedesc numai la testeri.
