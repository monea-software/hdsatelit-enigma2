SUMMARY = "HDSatelit: modelele tessdata_fast pentru hds-ocr"
DESCRIPTION = "Modelele LSTM rapide (tessdata_fast, Apache-2.0) pentru hds-ocr, in /usr/share/hds-ocr/tessdata. \
Fiecare limba e pachet separat (hds-ocr-modele-<model>). hds-ocr-modele aduce in imagine numai limbile cu cele mai \
multe subtitrari DVB (HDS_OCR_IMAGINE, 23,9 MB) si lista modelelor care se descarca la cerere de pe receptor \
(hds-ocr-modele-lista: /usr/share/hds-ocr/modele.json cu marimea si sha256 al fiecaruia, plus LICENSE). \
Fisierele sunt luate individual de la commitul fix al depozitului tessdata_fast (nu tot depozitul)."
LICENSE = "Apache-2.0"
TESSDATA_REV = "87416418657359cb625c412a48b6e1d6d41c29bd"
LIC_FILES_CHKSUM = "file://tessdata_fast-${TESSDATA_REV}-LICENSE;md5=3b83ef96387f14655fc854ddc3c6bd57"
PV = "4.1.0+git87416418"
PR = "r3"

TD_URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/${TESSDATA_REV}"
TD_DL = "downloadfilename=tessdata_fast-${TESSDATA_REV}"
SRC_URI = "file://hds-ocr-modele.json \
           ${TD_URL}/LICENSE;name=license;${TD_DL}-LICENSE \
           ${TD_URL}/afr.traineddata;name=afr;${TD_DL}-afr.traineddata \
           ${TD_URL}/amh.traineddata;name=amh;${TD_DL}-amh.traineddata \
           ${TD_URL}/ara.traineddata;name=ara;${TD_DL}-ara.traineddata \
           ${TD_URL}/asm.traineddata;name=asm;${TD_DL}-asm.traineddata \
           ${TD_URL}/aze.traineddata;name=aze;${TD_DL}-aze.traineddata \
           ${TD_URL}/aze_cyrl.traineddata;name=aze_cyrl;${TD_DL}-aze_cyrl.traineddata \
           ${TD_URL}/bel.traineddata;name=bel;${TD_DL}-bel.traineddata \
           ${TD_URL}/ben.traineddata;name=ben;${TD_DL}-ben.traineddata \
           ${TD_URL}/bod.traineddata;name=bod;${TD_DL}-bod.traineddata \
           ${TD_URL}/bos.traineddata;name=bos;${TD_DL}-bos.traineddata \
           ${TD_URL}/bre.traineddata;name=bre;${TD_DL}-bre.traineddata \
           ${TD_URL}/bul.traineddata;name=bul;${TD_DL}-bul.traineddata \
           ${TD_URL}/cat.traineddata;name=cat;${TD_DL}-cat.traineddata \
           ${TD_URL}/ceb.traineddata;name=ceb;${TD_DL}-ceb.traineddata \
           ${TD_URL}/ces.traineddata;name=ces;${TD_DL}-ces.traineddata \
           ${TD_URL}/chi_sim.traineddata;name=chi_sim;${TD_DL}-chi_sim.traineddata \
           ${TD_URL}/chi_sim_vert.traineddata;name=chi_sim_vert;${TD_DL}-chi_sim_vert.traineddata \
           ${TD_URL}/chi_tra.traineddata;name=chi_tra;${TD_DL}-chi_tra.traineddata \
           ${TD_URL}/chi_tra_vert.traineddata;name=chi_tra_vert;${TD_DL}-chi_tra_vert.traineddata \
           ${TD_URL}/chr.traineddata;name=chr;${TD_DL}-chr.traineddata \
           ${TD_URL}/cos.traineddata;name=cos;${TD_DL}-cos.traineddata \
           ${TD_URL}/cym.traineddata;name=cym;${TD_DL}-cym.traineddata \
           ${TD_URL}/dan.traineddata;name=dan;${TD_DL}-dan.traineddata \
           ${TD_URL}/deu.traineddata;name=deu;${TD_DL}-deu.traineddata \
           ${TD_URL}/deu_latf.traineddata;name=deu_latf;${TD_DL}-deu_latf.traineddata \
           ${TD_URL}/div.traineddata;name=div;${TD_DL}-div.traineddata \
           ${TD_URL}/dzo.traineddata;name=dzo;${TD_DL}-dzo.traineddata \
           ${TD_URL}/ell.traineddata;name=ell;${TD_DL}-ell.traineddata \
           ${TD_URL}/eng.traineddata;name=eng;${TD_DL}-eng.traineddata \
           ${TD_URL}/enm.traineddata;name=enm;${TD_DL}-enm.traineddata \
           ${TD_URL}/epo.traineddata;name=epo;${TD_DL}-epo.traineddata \
           ${TD_URL}/equ.traineddata;name=equ;${TD_DL}-equ.traineddata \
           ${TD_URL}/est.traineddata;name=est;${TD_DL}-est.traineddata \
           ${TD_URL}/eus.traineddata;name=eus;${TD_DL}-eus.traineddata \
           ${TD_URL}/fao.traineddata;name=fao;${TD_DL}-fao.traineddata \
           ${TD_URL}/fas.traineddata;name=fas;${TD_DL}-fas.traineddata \
           ${TD_URL}/fil.traineddata;name=fil;${TD_DL}-fil.traineddata \
           ${TD_URL}/fin.traineddata;name=fin;${TD_DL}-fin.traineddata \
           ${TD_URL}/fra.traineddata;name=fra;${TD_DL}-fra.traineddata \
           ${TD_URL}/deu_latf.traineddata;name=frk;${TD_DL}-frk.traineddata \
           ${TD_URL}/frm.traineddata;name=frm;${TD_DL}-frm.traineddata \
           ${TD_URL}/fry.traineddata;name=fry;${TD_DL}-fry.traineddata \
           ${TD_URL}/gla.traineddata;name=gla;${TD_DL}-gla.traineddata \
           ${TD_URL}/gle.traineddata;name=gle;${TD_DL}-gle.traineddata \
           ${TD_URL}/glg.traineddata;name=glg;${TD_DL}-glg.traineddata \
           ${TD_URL}/grc.traineddata;name=grc;${TD_DL}-grc.traineddata \
           ${TD_URL}/guj.traineddata;name=guj;${TD_DL}-guj.traineddata \
           ${TD_URL}/hat.traineddata;name=hat;${TD_DL}-hat.traineddata \
           ${TD_URL}/heb.traineddata;name=heb;${TD_DL}-heb.traineddata \
           ${TD_URL}/hin.traineddata;name=hin;${TD_DL}-hin.traineddata \
           ${TD_URL}/hrv.traineddata;name=hrv;${TD_DL}-hrv.traineddata \
           ${TD_URL}/hun.traineddata;name=hun;${TD_DL}-hun.traineddata \
           ${TD_URL}/hye.traineddata;name=hye;${TD_DL}-hye.traineddata \
           ${TD_URL}/iku.traineddata;name=iku;${TD_DL}-iku.traineddata \
           ${TD_URL}/ind.traineddata;name=ind;${TD_DL}-ind.traineddata \
           ${TD_URL}/isl.traineddata;name=isl;${TD_DL}-isl.traineddata \
           ${TD_URL}/ita.traineddata;name=ita;${TD_DL}-ita.traineddata \
           ${TD_URL}/ita_old.traineddata;name=ita_old;${TD_DL}-ita_old.traineddata \
           ${TD_URL}/jav.traineddata;name=jav;${TD_DL}-jav.traineddata \
           ${TD_URL}/jpn.traineddata;name=jpn;${TD_DL}-jpn.traineddata \
           ${TD_URL}/jpn_vert.traineddata;name=jpn_vert;${TD_DL}-jpn_vert.traineddata \
           ${TD_URL}/kan.traineddata;name=kan;${TD_DL}-kan.traineddata \
           ${TD_URL}/kat.traineddata;name=kat;${TD_DL}-kat.traineddata \
           ${TD_URL}/kat_old.traineddata;name=kat_old;${TD_DL}-kat_old.traineddata \
           ${TD_URL}/kaz.traineddata;name=kaz;${TD_DL}-kaz.traineddata \
           ${TD_URL}/khm.traineddata;name=khm;${TD_DL}-khm.traineddata \
           ${TD_URL}/kir.traineddata;name=kir;${TD_DL}-kir.traineddata \
           ${TD_URL}/kmr.traineddata;name=kmr;${TD_DL}-kmr.traineddata \
           ${TD_URL}/kor.traineddata;name=kor;${TD_DL}-kor.traineddata \
           ${TD_URL}/kor_vert.traineddata;name=kor_vert;${TD_DL}-kor_vert.traineddata \
           ${TD_URL}/lao.traineddata;name=lao;${TD_DL}-lao.traineddata \
           ${TD_URL}/lat.traineddata;name=lat;${TD_DL}-lat.traineddata \
           ${TD_URL}/lav.traineddata;name=lav;${TD_DL}-lav.traineddata \
           ${TD_URL}/lit.traineddata;name=lit;${TD_DL}-lit.traineddata \
           ${TD_URL}/ltz.traineddata;name=ltz;${TD_DL}-ltz.traineddata \
           ${TD_URL}/mal.traineddata;name=mal;${TD_DL}-mal.traineddata \
           ${TD_URL}/mar.traineddata;name=mar;${TD_DL}-mar.traineddata \
           ${TD_URL}/mkd.traineddata;name=mkd;${TD_DL}-mkd.traineddata \
           ${TD_URL}/mlt.traineddata;name=mlt;${TD_DL}-mlt.traineddata \
           ${TD_URL}/mon.traineddata;name=mon;${TD_DL}-mon.traineddata \
           ${TD_URL}/mri.traineddata;name=mri;${TD_DL}-mri.traineddata \
           ${TD_URL}/msa.traineddata;name=msa;${TD_DL}-msa.traineddata \
           ${TD_URL}/mya.traineddata;name=mya;${TD_DL}-mya.traineddata \
           ${TD_URL}/nep.traineddata;name=nep;${TD_DL}-nep.traineddata \
           ${TD_URL}/nld.traineddata;name=nld;${TD_DL}-nld.traineddata \
           ${TD_URL}/nor.traineddata;name=nor;${TD_DL}-nor.traineddata \
           ${TD_URL}/oci.traineddata;name=oci;${TD_DL}-oci.traineddata \
           ${TD_URL}/ori.traineddata;name=ori;${TD_DL}-ori.traineddata \
           ${TD_URL}/osd.traineddata;name=osd;${TD_DL}-osd.traineddata \
           ${TD_URL}/pan.traineddata;name=pan;${TD_DL}-pan.traineddata \
           ${TD_URL}/pol.traineddata;name=pol;${TD_DL}-pol.traineddata \
           ${TD_URL}/por.traineddata;name=por;${TD_DL}-por.traineddata \
           ${TD_URL}/pus.traineddata;name=pus;${TD_DL}-pus.traineddata \
           ${TD_URL}/que.traineddata;name=que;${TD_DL}-que.traineddata \
           ${TD_URL}/ron.traineddata;name=ron;${TD_DL}-ron.traineddata \
           ${TD_URL}/rus.traineddata;name=rus;${TD_DL}-rus.traineddata \
           ${TD_URL}/san.traineddata;name=san;${TD_DL}-san.traineddata \
           ${TD_URL}/sin.traineddata;name=sin;${TD_DL}-sin.traineddata \
           ${TD_URL}/slk.traineddata;name=slk;${TD_DL}-slk.traineddata \
           ${TD_URL}/slv.traineddata;name=slv;${TD_DL}-slv.traineddata \
           ${TD_URL}/snd.traineddata;name=snd;${TD_DL}-snd.traineddata \
           ${TD_URL}/spa.traineddata;name=spa;${TD_DL}-spa.traineddata \
           ${TD_URL}/spa_old.traineddata;name=spa_old;${TD_DL}-spa_old.traineddata \
           ${TD_URL}/sqi.traineddata;name=sqi;${TD_DL}-sqi.traineddata \
           ${TD_URL}/srp.traineddata;name=srp;${TD_DL}-srp.traineddata \
           ${TD_URL}/srp_latn.traineddata;name=srp_latn;${TD_DL}-srp_latn.traineddata \
           ${TD_URL}/sun.traineddata;name=sun;${TD_DL}-sun.traineddata \
           ${TD_URL}/swa.traineddata;name=swa;${TD_DL}-swa.traineddata \
           ${TD_URL}/swe.traineddata;name=swe;${TD_DL}-swe.traineddata \
           ${TD_URL}/syr.traineddata;name=syr;${TD_DL}-syr.traineddata \
           ${TD_URL}/tam.traineddata;name=tam;${TD_DL}-tam.traineddata \
           ${TD_URL}/tat.traineddata;name=tat;${TD_DL}-tat.traineddata \
           ${TD_URL}/tel.traineddata;name=tel;${TD_DL}-tel.traineddata \
           ${TD_URL}/tgk.traineddata;name=tgk;${TD_DL}-tgk.traineddata \
           ${TD_URL}/tha.traineddata;name=tha;${TD_DL}-tha.traineddata \
           ${TD_URL}/tir.traineddata;name=tir;${TD_DL}-tir.traineddata \
           ${TD_URL}/ton.traineddata;name=ton;${TD_DL}-ton.traineddata \
           ${TD_URL}/tur.traineddata;name=tur;${TD_DL}-tur.traineddata \
           ${TD_URL}/uig.traineddata;name=uig;${TD_DL}-uig.traineddata \
           ${TD_URL}/ukr.traineddata;name=ukr;${TD_DL}-ukr.traineddata \
           ${TD_URL}/urd.traineddata;name=urd;${TD_DL}-urd.traineddata \
           ${TD_URL}/uzb.traineddata;name=uzb;${TD_DL}-uzb.traineddata \
           ${TD_URL}/uzb_cyrl.traineddata;name=uzb_cyrl;${TD_DL}-uzb_cyrl.traineddata \
           ${TD_URL}/vie.traineddata;name=vie;${TD_DL}-vie.traineddata \
           ${TD_URL}/yid.traineddata;name=yid;${TD_DL}-yid.traineddata \
           ${TD_URL}/yor.traineddata;name=yor;${TD_DL}-yor.traineddata"
SRC_URI[license.sha256sum] = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
SRC_URI[afr.sha256sum] = "126d480bfae95be2a911ed4916465e27bde75fea2da631e21b96762e5f239646"
SRC_URI[amh.sha256sum] = "3ec3311833a108e07d58a1152b00c0cf1848752e4f85769d46e8ca2b718a2ccc"
SRC_URI[ara.sha256sum] = "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729"
SRC_URI[asm.sha256sum] = "299c7f6135ac72ca4820d4c39e3cf65b32b24127fc78c4938d11153adbb9fa77"
SRC_URI[aze.sha256sum] = "a365310848aecb739f19369cb3831d4660fcd9345d798e91a3042455f9ccc9f0"
SRC_URI[aze_cyrl.sha256sum] = "2e96ab67817819e14a3a2d6250261130457c8e78dde3077841ab391fe003551c"
SRC_URI[bel.sha256sum] = "9c6668a0b202f3dcfe074b64620d108e1902ca7498a40b5a11b4a3da6112d58f"
SRC_URI[ben.sha256sum] = "31163084c279aaebd376216f0c3d5c17ad4b5fee8db49dae79c20000b5de5964"
SRC_URI[bod.sha256sum] = "1aab1db8dae337dfc8fa0f94a1c137c47e4c7857c3e6b30093ec726cef912a0b"
SRC_URI[bos.sha256sum] = "6cc8cc87cf1afbfa6a41febb725dbadb14bed96a46685906440a6eb8a7892f04"
SRC_URI[bre.sha256sum] = "db8b31f76b986d63b82dfff9e84e252bf5f7dc53d9128167aaab18b3ec96dd49"
SRC_URI[bul.sha256sum] = "aebc9b0fcc8cfaf8a9f38a02bb7b85052bd850744696a2c11cf0081820e5b21e"
SRC_URI[cat.sha256sum] = "250db73cd5b380d2798581295dc12f20d0828cdb335a65d833d12dfdbf57117d"
SRC_URI[ceb.sha256sum] = "346a39de801495c93ece6656d018d7d19d298af7db42d82ebae99dfe8ee14961"
SRC_URI[ces.sha256sum] = "934bcaf97ef3348413263331131c9fa7f55f30db333c711929c124fb635f7e1b"
SRC_URI[chi_sim.sha256sum] = "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730"
SRC_URI[chi_sim_vert.sha256sum] = "20590de84725bab69cde93bd6e8ed360a13cc5421a7e7364ddeb93e9af53d6da"
SRC_URI[chi_tra.sha256sum] = "529c5b5797d64b126065cd55f2bb4c7fd7b15790798091b1ff259941a829330b"
SRC_URI[chi_tra_vert.sha256sum] = "1df02a4b210e5c217b783819538b63e9dfe6904e2b5e53b62664f1b9f7a989d0"
SRC_URI[chr.sha256sum] = "a4da60d844ebb9dbaeb8843a92290083c1fd275b167fc9c9686d790ccd311fab"
SRC_URI[cos.sha256sum] = "018952d1b4b3d4fd6ee5ebbacf90603c9cef6221951359937c274fe1f190f8d3"
SRC_URI[cym.sha256sum] = "7f6ee3374749645a7c92dfe773f5c3d6492194d371712ecfd775edc53c363fb4"
SRC_URI[dan.sha256sum] = "acb1fd074487a31d1294fcdfd7d7c673467ffd8aeacb2ccd61ebcbf04eb4e2fa"
SRC_URI[deu.sha256sum] = "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d"
SRC_URI[deu_latf.sha256sum] = "7cd1b541e9d3884b9546a7d292c4f349cdb45ff646b4b43166dfc5099a8ad1a1"
SRC_URI[div.sha256sum] = "06051412588963b34b663cc59a468dbf10753329f015ccd574ee711e8c6b84c3"
SRC_URI[dzo.sha256sum] = "364d244fad3f8d4438c9f7ee7642b9b876a4620cf76c0115619b979d6bfef1fa"
SRC_URI[ell.sha256sum] = "4fba8a0b461038d51f1c20d043d4f2ac38c4e778f1b90830847f7bd8fa3ba726"
SRC_URI[eng.sha256sum] = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"
SRC_URI[enm.sha256sum] = "d312ab5aafc9f99a78082c75e035b0873d2da6cb6d95cde03e219c1b26750034"
SRC_URI[epo.sha256sum] = "71181a6a07af3812aeedfa1aa993623424f4b8a6aac3e271b36ec11774e674d9"
SRC_URI[equ.sha256sum] = "8f660323d8a7b7a0e8d2fae1a3439e6e470222bfbb990b2ab7fe9e1fb4791c0b"
SRC_URI[est.sha256sum] = "515d4a773682b286369511e83fe412bcff16a92a886f99c761c1d760a7e30456"
SRC_URI[eus.sha256sum] = "40e7418296c355d9fd9ca843d115c51e740089e576e887443e61704823cd6624"
SRC_URI[fao.sha256sum] = "0ed46203c283c952b7de0530d1c6e6ac9a25a79773fb89cadd149275ffea9a80"
SRC_URI[fas.sha256sum] = "db1c0a91208aff00d3cf1ed2c1d23f76419afd5f024688b4f71adc3f2ce4a505"
SRC_URI[fil.sha256sum] = "2b17f68014ab44b88b5e2334ebcd0ce0090d9af7c6fbef6fab22e0bbd9a934dd"
SRC_URI[fin.sha256sum] = "61a04cd62b507c3d9ae0e1cda399e6715ebf49dea9df47897c8acdcd3bd3e13c"
SRC_URI[fra.sha256sum] = "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"
SRC_URI[frk.sha256sum] = "7cd1b541e9d3884b9546a7d292c4f349cdb45ff646b4b43166dfc5099a8ad1a1"
SRC_URI[frm.sha256sum] = "3fe6eed7108136a85dbbf53baf23d9fb435afe1262323f5fba7711b6c6048728"
SRC_URI[fry.sha256sum] = "7c9dbc47ef3848e33b623d1b927dd4d998ed39ff750fbc0f14aeb0f627b5da15"
SRC_URI[gla.sha256sum] = "cb7b206d9f56b601d1666683ea8a516c8bb9c04362dbb874fc9665b339b72adf"
SRC_URI[gle.sha256sum] = "2fe9ba6119aac7e2a20d6cfb69ed91afe9520f41bc7e3a903f84280f2663858d"
SRC_URI[glg.sha256sum] = "7947619c5544d86849f563bd737ad90dbea9f5319fbd838c4747a7a1cd40b260"
SRC_URI[grc.sha256sum] = "57b735557eeb67503803cf9f99786dd0b62417931352601952a0b1a23b6c4759"
SRC_URI[guj.sha256sum] = "fa69658614b4946a9afae8853d67e0689838803dfa3d12c2e35ec53ee6f8df34"
SRC_URI[hat.sha256sum] = "842e489a0e0eb12c72b5cb12e9e6624aae5928de1d097d76445474c263ce8b5a"
SRC_URI[heb.sha256sum] = "11f9e43ab227f786352a50f75c94c2e9906f1baba86d93276da19da7ce0904db"
SRC_URI[hin.sha256sum] = "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825"
SRC_URI[hrv.sha256sum] = "9e515d9832ce259dbab550b1cc6b998f8b929faf2edacaaca981b05adb130571"
SRC_URI[hun.sha256sum] = "35067e7cfe102dcdc953f9a758fdfaa6296b17a1ee6d874ee780fa306430b9fb"
SRC_URI[hye.sha256sum] = "b701d0d95799a716143dedb0197504e56f27a1bb133d6607ff5778c6988cb67c"
SRC_URI[iku.sha256sum] = "81ef16ee0fa0a3548c8a2d1ff10786e3278b6720e51cefd9a81a506f52660223"
SRC_URI[ind.sha256sum] = "69786901da87ab8766c1ea7fbb10b28f2110c14da3f6c8f2735df131fba95d88"
SRC_URI[isl.sha256sum] = "5ec828c363f3f0062c3caf08216677cf5f3c0c981b05fab445123a16b98f10a9"
SRC_URI[ita.sha256sum] = "b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827"
SRC_URI[ita_old.sha256sum] = "ee85de25acf70d5eeefdb3012424814a18ab368183099cc2c3f2fe2d3dce3b02"
SRC_URI[jav.sha256sum] = "46107b6bed3bf2d9617e5e192e52524e368242543fead1a7175c363dddd400f2"
SRC_URI[jpn.sha256sum] = "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d"
SRC_URI[jpn_vert.sha256sum] = "bf1e2640954691797e2dc14f38533e601b59ee37958698ae0f0b81dc6f09c71b"
SRC_URI[kan.sha256sum] = "bd31e6b6ae93271e3bcf5383d306d8eefbb91542937cd6d735a5930c970e61d8"
SRC_URI[kat.sha256sum] = "557abb6f1c68bc1b286f1bdd00bb6b82f85a427a91899807dab6c2f6c7986731"
SRC_URI[kat_old.sha256sum] = "7b77290303d5d88db6adc5b679d1eb876e3c62f64c8999e919bcb4608af379bc"
SRC_URI[kaz.sha256sum] = "fcc01eed3815a42b9c6321c4c9d3606f39b166cbf95ade98b7d8d12063eae53d"
SRC_URI[khm.sha256sum] = "47f110575341b322052f3becbefee61a3ecf1ef549352b5d4d33d28afe30d099"
SRC_URI[kir.sha256sum] = "9777956300900b528d26932cf80693f95e75143433fb851d567194bcc38a31ae"
SRC_URI[kmr.sha256sum] = "a3ef2daa828399ca8d6ae69edfa21ed21aa5abb3f868e2024d3235406312e7b6"
SRC_URI[kor.sha256sum] = "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2"
SRC_URI[kor_vert.sha256sum] = "c28f19dee36927baba5215fb793a3c00fff3ef2cfbcaa100122401d8f4374869"
SRC_URI[lao.sha256sum] = "20124962e93e68121e02c49a949d1f9df5db87dd62e5e4aa578362ca532444f8"
SRC_URI[lat.sha256sum] = "3859d8ba60404f4b79830622625bbc76fb4ee2808eac1ad360ffa77f0a533328"
SRC_URI[lav.sha256sum] = "7d9eaf22254b381f18b806cd6cb647862a397a7221adbce3e22cc421793a8847"
SRC_URI[lit.sha256sum] = "1e383df5b055583bc01cb5764ecdf74c540753f2cb3f8205e7105361da4bc989"
SRC_URI[ltz.sha256sum] = "5516a78efa30c050da7eb0727fec3de59670c19735c00678a67fdad98e4b3ec1"
SRC_URI[mal.sha256sum] = "bd05cbf1b197e7810d2903419aedb06f9ef77bfedf50b358673c1d18d707cdb4"
SRC_URI[mar.sha256sum] = "0ba3f2d116972e72fe9e176bc84c38e81dfb6670f4ed1f7f6c8e16a27da7cb61"
SRC_URI[mkd.sha256sum] = "58622bf154830fa62103359938564aeb8112b929759e22a48224f3ecfaac34c6"
SRC_URI[mlt.sha256sum] = "3040b443d5d49e4183da0eaaf58d1033c3a616153d35d2342a56777f9bbb31c7"
SRC_URI[mon.sha256sum] = "a151a3806d61ac43619cd383896d551ba5c3b07388ffec6fc83c8c604d677570"
SRC_URI[mri.sha256sum] = "8552be985e8fa0210d6d815d736151d645089b590a56f2d92391fb864e8bf9c9"
SRC_URI[msa.sha256sum] = "e41a3e5febfec50c90371eb1cbb17a48b10cad387900e3420b1f134c1b766cba"
SRC_URI[mya.sha256sum] = "02aa6c25cfe9e583fa7b5d4131eac948f962308983f0f397df077dea58212b03"
SRC_URI[nep.sha256sum] = "280ba9450b4f21afbf5985e0de87857b75a972577c50ef0603c141ddde4f1cb8"
SRC_URI[nld.sha256sum] = "ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6"
SRC_URI[nor.sha256sum] = "0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2"
SRC_URI[oci.sha256sum] = "747b9be4c5b80b4c730ce4f426a3b85060a1bb0de54cd566fcbdcb7f407940c9"
SRC_URI[ori.sha256sum] = "36f3135e61d501a3acfad41f5fe60b8e791274fff4c5375c969fdcca980cdbac"
SRC_URI[osd.sha256sum] = "9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff"
SRC_URI[pan.sha256sum] = "1ec0907fc3534065ea9ae190c6bb7ec9e5c74fd9d2fa996aaec7407f11ad8131"
SRC_URI[pol.sha256sum] = "c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2"
SRC_URI[por.sha256sum] = "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb"
SRC_URI[pus.sha256sum] = "f15550bfe3a20ca781cf5afb7b2af6ee769c6521cf4bb990848e72856b484600"
SRC_URI[que.sha256sum] = "9a3f78b010254ae237a7ca89e65e6d0c349221e437ac1575df1877e63a76bf57"
SRC_URI[ron.sha256sum] = "9adfde6b51ba4b97efd10ea37c3070fd3fc2bad7815e81f5c3c198cd96216cc9"
SRC_URI[rus.sha256sum] = "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225"
SRC_URI[san.sha256sum] = "a399958921c64e7d2319369ade1e74b4db2577744ac5bfeabd16663cf743b91c"
SRC_URI[sin.sha256sum] = "bc75c6df2375a30c9f7e759fa7d4b58ae3ecf9ce72668a702d01acb13e551422"
SRC_URI[slk.sha256sum] = "fbcc400a9c74c6a13d922fcb1211b655d1b165387b675ed75cd2dbd756b974a5"
SRC_URI[slv.sha256sum] = "b937632c17ce5fdf20535d25feec044da10a0c4c8234f4302d5606fd671cf60d"
SRC_URI[snd.sha256sum] = "f25cae3b325b0a6dc4dd5d8aeb3ac40b129a18bdd92666317022ee198f7878a7"
SRC_URI[spa.sha256sum] = "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464"
SRC_URI[spa_old.sha256sum] = "11d89a6763ff134ef8f7e41b995974d36fba5d1a807156d3202d7bf991bb1823"
SRC_URI[sqi.sha256sum] = "1d89621d9afe8ddf35b403ecf8951edea52c3a960d241f287b1a7b2c5ba8daac"
SRC_URI[srp.sha256sum] = "aa41ae3d9cc705e60d398ab38a5c3cc8b772c0d420c7d4f0859beb13d0e321b6"
SRC_URI[srp_latn.sha256sum] = "54b2e001bd8a336bdffc249c1487b8b7cb712f0a031f2551930ba050ebefa2a0"
SRC_URI[sun.sha256sum] = "fa939213b005b3477a1032b7222f63cd0b0ac486f83fd9554caf653d6e6c6ffe"
SRC_URI[swa.sha256sum] = "395439d1ec308535066cbaea9b15e0e4cc81f8609170af76ab7e7e8d3ec42f3e"
SRC_URI[swe.sha256sum] = "f7304988d41f833efebcc2d529df54b1903ecebbc3da1faabd19a0fddd4fe586"
SRC_URI[syr.sha256sum] = "7435b43466da8343619bdc43c4da8dc8581f21aab3337fa1bd22ed8a8c10af04"
SRC_URI[tam.sha256sum] = "d02fbec24be4b07e32e80d0ccfc3b6b67a3c5d61c9d0a7c8532677990912c6ec"
SRC_URI[tat.sha256sum] = "7ad946d753f4b9688e4e4bcf525a931f486da4aaa9020e32b6a7262718bdf093"
SRC_URI[tel.sha256sum] = "d10691fddd5b67802e1c12800ebb321d3b8bcd8d24a2ac3ff206f93188c04ab5"
SRC_URI[tgk.sha256sum] = "7b32ed1374649b9b44b9a20ed07f1e86c1e1004c3bd11ce182496a47a18cb321"
SRC_URI[tha.sha256sum] = "294227cc2d1292b0acb28d61d4115c88252b96d466ca90b417cf4cf0c67bf07c"
SRC_URI[tir.sha256sum] = "73d7430c22a062b061f603a2c1d70c4ea4aa092f7a932a97921926e15b4fdb3d"
SRC_URI[ton.sha256sum] = "23d36448a3c59499da59502419ffcaa279056fa369a0fa2c798e066321d01bd1"
SRC_URI[tur.sha256sum] = "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7"
SRC_URI[uig.sha256sum] = "163b360268c39fc69e0c0dc9299c06dfe7a6c51ef8f33766da75022217b69b22"
SRC_URI[ukr.sha256sum] = "d59e53e2bded32f4445f124b4b00240fcac7e8044c003ab822ccb94f0b3db59b"
SRC_URI[urd.sha256sum] = "62e8250ce2a994106e313a82e26a516a39e2cf159d0ce3c5b5008387fd0d555f"
SRC_URI[uzb.sha256sum] = "0e39021eefe692906b50d9bd22e580fa57fe43fa35db6846ad8b6369ddc21ea8"
SRC_URI[uzb_cyrl.sha256sum] = "a2fe0b3f0eb4a5e46252470160ad51cc5f3c4c0f390ba67d1911beb0dbe80cc8"
SRC_URI[vie.sha256sum] = "79df64caf7bcfb2a27df5042ecb6121e196eada34da774956995747636d5bfa1"
SRC_URI[yid.sha256sum] = "f9a3d74076460a505dc0c6b59a0f5bd1108c6436d570954223b3695988d1666d"
SRC_URI[yor.sha256sum] = "17ab3855f1ba9056183759a84e4c11cebf417a7d3c8c2cdcc37537d7fbffba3d"

S = "${UNPACKDIR}"

inherit allarch

# modelele facute ca pachete (cate unul pe limba, pentru un feed); in imagine intra numai HDS_OCR_IMAGINE, prin
# hds-ocr-modele. Celelalte limbi din lista (hds-ocr-modele.json) se descarca pe receptor la cerere, direct de la
# commitul fix, verificate cu sha256 din lista (Components/HdsOcrModele.py).
HDS_OCR_LANGS = "afr amh ara asm aze aze_cyrl bel ben bod bos bre bul cat ceb ces chi_sim chi_sim_vert chi_tra chi_tra_vert chr cos cym dan deu deu_latf div dzo ell eng enm epo equ est eus fao fas fil fin fra frk frm fry gla gle glg grc guj hat heb hin hrv hun hye iku ind isl ita ita_old jav jpn jpn_vert kan kat kat_old kaz khm kir kmr kor kor_vert lao lat lav lit ltz mal mar mkd mlt mon mri msa mya nep nld nor oci ori osd pan pol por pus que ron rus san sin slk slv snd spa spa_old sqi srp srp_latn sun swa swe syr tam tat tel tgk tha tir ton tur uig ukr urd uzb uzb_cyrl vie yid yor"
HDS_OCR_IMAGINE = "ron fra pol deu ces hun spa ita eng ara"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/hds-ocr/tessdata
    for l in ${HDS_OCR_LANGS}; do
        install -m 0644 ${S}/tessdata_fast-${TESSDATA_REV}-$l.traineddata ${D}${datadir}/hds-ocr/tessdata/$l.traineddata
    done
    install -m 0644 ${S}/hds-ocr-modele.json ${D}${datadir}/hds-ocr/modele.json
    install -m 0644 ${S}/tessdata_fast-${TESSDATA_REV}-LICENSE ${D}${datadir}/hds-ocr/LICENSE
}

# proba care cade: lista din imagine are acelasi commit, aceleasi sha256 pentru modelele facute aici si aceeasi
# licenta; limbile din imagine sunt aceleasi in reteta si in lista
python hds_ocr_verifica_lista() {
    import hashlib, json, os
    D = d.getVar('D')
    base = os.path.join(D, d.getVar('datadir').lstrip('/'), 'hds-ocr')
    with open(os.path.join(base, 'modele.json')) as f:
        lista = json.load(f)
    def sha(p):
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''):
                h.update(b)
        return h.hexdigest()
    if lista.get('commit') != d.getVar('TESSDATA_REV'):
        bb.fatal('hds-ocr-modele.json: alt commit (%s)' % lista.get('commit'))
    if lista.get('licenta_sha256') != sha(os.path.join(base, 'LICENSE')):
        bb.fatal('hds-ocr-modele.json: sha256 al licentei nu se potriveste')
    for l in d.getVar('HDS_OCR_LANGS').split():
        m = lista.get('modele', {}).get(l)
        p = os.path.join(base, 'tessdata', l + '.traineddata')
        if not m or m.get('sha256') != sha(p) or m.get('marime') != os.path.getsize(p):
            bb.fatal('hds-ocr-modele.json: modelul %s lipseste sau nu se potriveste' % l)
    if sorted(lista.get('in_imagine') or []) != sorted(d.getVar('HDS_OCR_IMAGINE').split()):
        bb.fatal('hds-ocr-modele.json: in_imagine difera de HDS_OCR_IMAGINE')
}
do_install[postfuncs] += "hds_ocr_verifica_lista"

python () {
    pn = d.getVar('PN')
    pkgs = []
    for l in d.getVar('HDS_OCR_LANGS').split():
        p = '%s-%s' % (pn, l.replace('_', '-'))
        pkgs.append(p)
        d.setVar('FILES:' + p, '${datadir}/hds-ocr/tessdata/%s.traineddata' % l)
        d.setVar('SUMMARY:' + p, 'Modelul tessdata_fast %s pentru hds-ocr' % l)
    d.setVar('PACKAGES', pn + ' ' + pn + '-lista ' + ' '.join(pkgs))
    d.setVar('RDEPENDS:' + pn, ' '.join(['%s-%s' % (pn, l) for l in d.getVar('HDS_OCR_IMAGINE').split()] + [pn + '-lista']))
}

ALLOW_EMPTY:${PN} = "1"
FILES:${PN} = ""
SUMMARY:${PN}-lista = "Lista modelelor OCR care se descarca la cerere (marimea, sha256) si licenta lor"
FILES:${PN}-lista = "${datadir}/hds-ocr/modele.json ${datadir}/hds-ocr/LICENSE"
