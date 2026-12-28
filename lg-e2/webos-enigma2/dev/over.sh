# SPDX-License-Identifier: GPL-2.0-only
# over.sh FOLDER: puts the files of FOLDER (root/..., env) in /tmp/hds-e2-proba of the television, for a trial package (trial.sh). RAM only.
ssh -F ~/.config/lgtv/ssh_config -o HostName=${LGTV_IP:?the address of the television} lgtv 'rm -rf /tmp/hds-e2-proba; mkdir -p /tmp/hds-e2-proba; cat > /tmp/hds-e2-proba/a.tar; cd /tmp/hds-e2-proba && tar xf a.tar && rm a.tar && chmod -R a+rX . && find . -type f' < <(tar cf - -C "$1" .)
