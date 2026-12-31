# Go modules of the features kept in hdsatelit-tailscale (go 1.27.4, GOARCH arm, arm64 and mipsle), pinned by sha256.
# Made from the module cache of a clean build with the same tags (hds-tools/binare-vpn); a new version needs a new list.
SRC_URI += "\
    gomod://github.com/gaissmai/bart;version=v0.29.0;sha256sum=af908402860b3b01a8c2d13a679630e308de12eca50070c61f0fd5d5b2037069 \
    gomod://github.com/go-json-experiment/json;version=v0.0.0-20260820222146-c27c302e5fc3;sha256sum=7cde0df93446eb825784b1af82c0af1fe0306008abf343342b9857df4250698e \
    gomod://github.com/golang/groupcache;version=v0.0.0-20241129210726-2c02b8208cf8;sha256sum=163367355442a630b12b0b452892cd98e99fcfdf7e40b68d358be73479cc1c23 \
    gomod://github.com/google/btree;version=v1.1.3;sha256sum=11b736bc8252b52fecdf346d3707ccf3a2b6d458ba21b4f843616fc12eeb30b2 \
    gomod://github.com/google/nftables;version=v0.3.0;sha256sum=70c243170b087a106d2635674d012d12eafa93c3972a1c96f61460693faf418f \
    gomod://github.com/huin/goupnp;version=v1.3.0;sha256sum=df663b90b9b3bf16e1cfa810a6c3dd904993e8c1155dbf65566ce0361f163dce \
    gomod://github.com/jsimonetti/rtnetlink;version=v1.4.2;sha256sum=08662e20c1a178734d79053305748f108c49f07fb8eae1a60b034165d21bd709 \
    gomod://github.com/kballard/go-shellquote;version=v0.0.0-20180428030007-95032a82bc51;sha256sum=ae4cb7b097dc4eb0c248dff00ed3bbf0f36984c4162ad1d615266084e58bd6cc \
    gomod://github.com/klauspost/compress;version=v1.20.2;sha256sum=f85b4729a966a3d0313310482a11b585f0be445a20b2ea0c967937fe14c17acc \
    gomod://github.com/mattn/go-isatty;version=v0.0.24;sha256sum=4fcffec0bae0ad4af7bf96e2497a817d85de64af19ffe31d82bda362148234b8 \
    gomod://github.com/mdlayher/netlink;version=v1.11.2;sha256sum=2fbb8a5962c22dfdeaecd18bc2a1215e863bfcfa2ba1a28a3703ce0ae014ba4a \
    gomod://github.com/mdlayher/socket;version=v0.7.0;sha256sum=1b84bcd3073dc5b9d3d44c4330e62b7e1879c647d2a85f94ae0ab41be667ebc7 \
    gomod://github.com/peterbourgon/ff/v3;version=v3.4.0;sha256sum=b49537268ce67eb755d773fdd2a3e1c9c6dec0731993a4f742080416eb9b12a6 \
    gomod://github.com/safchain/ethtool;version=v0.7.0;sha256sum=7a285eefd304a1b429db0c40e3a33308811e2e0a640b747703537ab94b34b0da \
    gomod://github.com/tailscale/netlink;version=v1.1.1-0.20240822203006-4d49adab4de7;sha256sum=a5195ef600f8d9a0fb8501eea85e4fe0321a74bd57dec88f07b8569d0ee4f55e \
    gomod://github.com/tailscale/wireguard-go;version=v0.0.0-20261204003109-5d2f71d36889;sha256sum=dc4092a612514cd6376c9c098936cd8e5d010b89ad81607b06e5df17e9c73e0e \
    gomod://github.com/vishvananda/netns;version=v0.0.5;sha256sum=07804b88c922c2a6780efe392ffef9d126eac584384eb3eb17bcadd34cfa9422 \
    gomod://go4.org/mem;version=v0.0.0-20240501181205-ae6ca9944745;sha256sum=9b5037a57122457fdc5c2c0a31e3996b44cf9dfcdee5c53ed72adfd88d077795 \
    gomod://go4.org/netipx;version=v0.0.0-20260823151212-3075585bcbeb;sha256sum=6d0c289f57693a2a5b7a64b4a7f79f0954ce8f7d451528fe602ea594fbcdffff \
    gomod://golang.org/x/crypto;version=v0.59.0;sha256sum=b5cff645013a39d6b3348dce3c53eb452de71309f9a6831c5b12b3f8d6caf1d2 \
    gomod://golang.org/x/exp;version=v0.0.0-20260908205506-85c1c2202aba;sha256sum=47318373d2349a65c11daee4239024de4170ced40d9c23add5523c78b5a13c07 \
    gomod://golang.org/x/net;version=v0.62.0;sha256sum=50e869800f4921e910eb6550369f937c7187d130a7f7f78a26ef9b589a7071a6 \
    gomod://golang.org/x/sync;version=v0.25.0;sha256sum=c27da17d7e217dec0c2f8c715e5ce2b92815fa76fc08da13c41a73dd6a67dfe0 \
    gomod://golang.org/x/sys;version=v0.50.0;sha256sum=b115e8a144a7c9d1df3ffb8af20b283e162844b5b624a97ee342955cca69b9e6 \
    gomod://golang.org/x/term;version=v0.48.0;sha256sum=3f6dfe1b6031005d556ad54027c191636299aa4496fd631d1b1dcd23ada8bec7 \
    gomod://golang.org/x/text;version=v0.44.0;sha256sum=e51c60a7d121a493048b1638023983ce183bd5d70df1db495423ce1415663202 \
    gomod://golang.org/x/time;version=v0.16.0;sha256sum=ac27777be8088859ba3b1bea3648064dc95ff8bac3023b1b059d1ab126dc729e \
    gomod://gvisor.dev/gvisor;version=v0.0.0-20261117040555-0303b2605d5e;sha256sum=9ebadf87073022ff70a099df3df5ebe3facc91376db91ab62741c5f72b95486f \
"
