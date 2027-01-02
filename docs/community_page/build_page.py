"""Build index.html with a basin picker from kru_src.html (the upper Krishna page) and the Upper Bhima facts.
Each basin's whole page body sits in a <template>; choosing a basin puts it into <main> and runs the page script again."""
import json, re, sys
import os
S = open('kru_src.html').read()
D = '/mnt/user-data/uploads/z/gw-bhu/finalcap/data/processed/'   # finalcap (2 Jan 2027): ranges from cap-and-check parameter sets
b0 = S.index('<body>'); m0 = S.index('<main>') + 6; m1 = S.index('</main>')
head = S[:b0]; kru = S[m0:m1]
sc = [(m.start(), m.end()) for m in re.finditer(r'<script(?: type="application/json" id="facts")?>.*?</script>', S[m1:], re.S)]
rest = S[m1:]
js1 = re.search(r'<script>(.*?)</script>', rest, re.S).group(1)
facts_kru = re.search(r'<script type="application/json" id="facts">.*?</script>', rest, re.S).group(0)
js2 = re.findall(r'<script>(.*?)</script>', rest, re.S)[1]
assert "'598379'" in js1
js1 = js1.replace("D.villages['598379']?'598379':", "D.villages[window.__VILL]?window.__VILL:")
# stale since the borewell fit was dropped (29 Dec)
kru = kru.replace("Numbers for borewells are the least certain on this page; a second version of the model is kept for borewell questions.", "Numbers for borewells are the least certain on this page.")

def rep(t, a, b, n=None):
    c = t.count(a)
    assert c >= 1 and (n is None or c == n), (a[:60], c)
    return t.replace(a, b)

bhu = kru
base = kru  # the Krishna page before the correction note: the other basins are built from it
VM = json.load(open(D + 'village_mws_view_Ashti.json'))
for _v in VM['villages'].values(): _v['name'] = _v['name'].title()
bhu = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
             lambda m: '<script type="application/json" id="vm-data">' + json.dumps(VM, separators=(',', ':')) + '</script>', bhu, flags=re.S)
for a, b in [('_e30a3.png', '_bhu_b10_3.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_bhu.png'), ('_kru.png', '_bhu.png'), ('locator_18_44157', 'locator_18_68343')]:
    bhu = rep(bhu, a, b)
WITH = ("<b>Do not use the borewell numbers on this card.</b> In the upper Bhima the model's deep groundwater rises and falls in the wrong seasons "
        "when checked against 126 borewell stations it had not seen. Read the open-well part only.")
R = [
 ("The pictures were redrawn on 28 December 2026 after the model was corrected. They have not yet been reviewed", "First draft for the upper Bhima, redrawn on 30 December 2026. The pictures have not yet been reviewed"),
 ("The pictures are for one small area near Ramdurg, Belagavi district, and for the upper Krishna basin as a whole.", "The pictures are for one small area near Bavi, Ashti tehsil, Bid district, and for the upper Bhima basin as a whole."),
 ("one micro-watershed near Ramdurg. These maps", "one micro-watershed near Bavi. These maps"),
 ("Map of India with the Krishna river basin shaded and the upper Krishna darker.", "Map of India with the Krishna river basin shaded and the upper Bhima darker."),
 ("The Krishna river basin, with the upper Krishna in dark blue.", "The Krishna river basin, with the upper Bhima in dark blue."),
 ("Map of the Krishna basin with the upper Krishna part shaded dark", "Map of the Krishna basin with the upper Bhima part shaded dark"),
 ("The upper Krishna is the part studied here: about 54,500 km² in Maharashtra, Karnataka and Goa.", "The upper Bhima is the part studied here: about 45,000 km²."),
 ("Map of the upper Krishna basin with one small micro-watershed marked in orange.", "Map of the upper Bhima basin with one small micro-watershed marked in orange."),
 ("<b>Upper Krishna.</b> It is divided into 4,515 micro-watersheds.", "<b>Upper Bhima.</b> It is divided into 3,697 micro-watersheds."),
 ("Near Ramdurg, Belagavi district: about 1,700 hectares, touching Dodamangadi, Turanur, Rankalkoppa, Chinchakhandi and Ramdurg town.", "Near Bavi, Ashti tehsil, Bid district: about 1,400 hectares, touching Bavi, Kapsi and Doithan."),
 ("</i>Upper Krishna</span>", "</i>Upper Bhima</span>"),
 ("Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 410 and 870 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 440 millimetres.",
  "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 330 and 930 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 600 millimetres."),
 ("A usual monsoon (June to October) brings about 440 mm here. The monsoons of 2018 and 2023 fell more than a quarter short: 2018 was the driest here and is the drought year on all the cards. 2023 was the driest monsoon for the upper Krishna as a whole.",
  "A usual monsoon (June to October) brings about 600 mm here. The monsoons of 2018 and 2023 fell more than a quarter short: 2018 was the driest, here and for the upper Bhima as a whole, and is the drought year on all the cards."),
 ("Two maps of the upper Krishna with this micro-watershed ringed. Left: the rock that holds groundwater: basalt over the north and west, granite and gneiss in the south-east, bands of schist and of sandstone and limestone between. Right: usual yearly rain: highest in the hills along the western edge, lowest in the middle, 650 to 750 millimetres over most of the area.",
  "Two maps of the upper Bhima with this micro-watershed ringed. Left: the rock that holds groundwater, basalt everywhere. Right: usual yearly rain in four classes, from under 650 to over 1,000 millimetres."),
 ("<b>Rock and rain across the upper Krishna.</b> This micro-watershed (ringed) lies on basalt, close to where granite begins, in the drier middle of the basin. All of it is hard rock, which holds little water. The rain map is from the rainfall record the model uses; in the hills at the far western edge the true rain is much higher than it shows.",
  "<b>Rock and rain across the upper Bhima.</b> The whole of the upper Bhima lies on basalt, a hard rock which holds little water. This micro-watershed (ringed) gets about 690 mm of rain in a usual year. The rain map is from the rainfall record the model uses."),
 ("The account can be seen for five villages that touch this micro-watershed", "The account can be seen for three villages that touch this micro-watershed"),
 ("<li>A town (Ramdurg) is left out of home and animal use, because towns have piped supply from elsewhere.</li>", ""),
 ("then the monsoon of 2018, the driest here, is put in", "then the monsoon of 2018, the driest here, is put in"),
 ("Two maps of the upper Krishna basin coloured by how much lower", "Two maps of the upper Bhima basin coloured by how much lower"),
 ("A map of the whole upper Krishna basin.", "A map of the whole upper Bhima basin."),
 ("falling quickly with distance. The stream brings about 280 thousand cubic metres less each year to the next micro-watershed below, and less than that further down.", "falling quickly with distance. The stream brings less water each year to the next micro-watershed below, and less than that further down."),
 ("Bars for a textile unit after no drought, one drought year, two in a row and three in a row. Three droughts alone lower open wells by about 1.0 metre and borewells by about 0.3 metres; with the textile unit the totals are about 1.5 and 1.2 metres.", "Bars for a textile unit after no drought, one drought year, two in a row and three in a row, for open wells and for borewells: the droughts alone, and what the textile unit adds."),
 ("almost unchanged beyond next door. The stream brings about 70 thousand cubic metres less each year", "almost unchanged beyond next door. The stream brings less water each year"),
 ("Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row. With three droughts open wells are about 1.2 metres deeper and borewells about 0.65 metres, of which the new borewells add about 0.2 and 0.4 metres.", "Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row, for open wells and for borewells: the droughts alone, and what the new borewells add."),
 ("Map of the upper Krishna basin coloured in four classes", "Map of the upper Bhima basin coloured in four classes"),
 ("water here about 1 centimetre higher, neighbours unchanged, and about 17 thousand cubic metres less each year in the stream", "water here slightly higher, neighbours unchanged, and a little less water each year in the stream"),
 ("Map of the upper Krishna basin coloured by the share of added recharge", "Map of the upper Bhima basin coloured by the share of added recharge"),
 ("The upper Krishna is divided into 4,515 micro-watersheds", "The upper Bhima is divided into 3,697 micro-watersheds"),
 ("The picture above is for hard rock, which is almost all of the upper Krishna (all but 3 of its 4,515 micro-watersheds).", "The picture above is for hard rock, which is all of the upper Bhima."),
 ("About 450 government observation wells in the upper Krishna", "About 355 government observation wells in the upper Bhima"),
 ("Open wells are off by about 3.5 metres and borewells by about 6 metres for the change over a season.", "Open wells are off by about 3 metres and borewells by about 7 metres for the change over a season."),
 ("November levels now match what is measured in open wells at the middle (about 3.3 metres), but about one micro-watershed in twelve still fills to the surface in most wet years, mostly where canals and tanks feed the ground. There, depths after a good monsoon are too shallow.",
  "November levels in open wells come out at about 3.0 metres at the middle, against 3.5 metres measured, and about one micro-watershed in eleven fills to the surface in most wet years. There, depths after a good monsoon are too shallow."),
 ("Numbers for borewells are the least certain on this page.", "Borewell numbers are withheld for the upper Bhima: checked against 126 borewell stations it had not seen, the model's deep groundwater rose and fell in the wrong seasons. The deep groundwater now moves the right way where the rain is 750 to 1,000 mm, but still the wrong way in the drier parts, where most of the stations are."),
 ("<li>Borewells: the depth shown is weak. Use it only to compare years, not as a depth to drill to.</li>", "<li>Borewells: do not use the borewell line for the upper Bhima. The model's deep groundwater moves in the wrong seasons here.</li>"),
 ("The example is Dodamangadi in Ramdurg tehsil, which lies almost wholly inside", "The example is Bavi in Ashti tehsil, four-fifths of which lies inside"),
 ("Two charts for Dodamangadi village", "Two charts for Bavi village"),
 ("groundwater balance for the upper Krishna basin (model version E30a3, 29 December 2026)", "groundwater balance for the upper Bhima basin (model version BHU_B10_3, 30 December 2026)"),
 ("Open-well depths were off by about 3.5 metres, and borewell depths by about 6 metres, at wells in districts the model had not seen.", "Open-well depths were off by about 3 metres, and borewell depths by about 7 metres, at wells in districts the model had not seen."),
]
for a, b in R:
    if bhu.count(a) != 1: print('MISS', bhu.count(a), a[:90]); continue
    bhu = bhu.replace(a, b)
bhu = rep(bhu, "The borewell numbers are a typical change for an area of this kind. The model was tested on borewells it had never seen, and it could not tell which borewell or which year changes more. Do not read the number as the level in your own borewell.", WITH, 3)
# U3: the picture is of borewells
bhu = rep(bhu, "<li>The real fall is likely to be larger than shown.", "<li><b>Do not use this picture for the upper Bhima yet.</b> It is drawn for borewells, and here the model's deep groundwater moves in the wrong seasons: at this micro-watershed it even shows borewells slightly shallower after droughts, which cannot be right.</li><li>The real fall is likely to be larger than shown.", 1)
bhu = re.sub(r'<span data-t="In this example the works raise the level[^"]*">.*?</span>', "In this example the sugarcane lowers open wells by two to three metres over the years, and the works change the level by a few centimetres at most. Works of this size do not make up for a crop change of this size.", bhu, count=1, flags=re.S)
for w in ('Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157'):
    left = [bhu[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', bhu, flags=re.S))]
    if left: print('LEFT', w, len(left), left[:6])
facts_bhu = '<script type="application/json" id="facts">' + json.dumps(json.load(open(D + 'card_facts_BHU_B10_3_18_68343.json')), separators=(',', ':')) + '</script>'

# ---- Upper Tungabhadra (TUU_T10_1, 30 Dec 2026): built from the Krishna page; borewell cards keep the Krishna caveat
DT = '/mnt/user-data/uploads/z/gw-tuu/finalcap/data/processed/'
VT = json.load(open(DT + 'village_mws_view_Davangere.json'))
for _v in VT['villages'].values(): _v['name'] = _v['name'].title()
tuu = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
             lambda m: '<script type="application/json" id="vm-data">' + json.dumps(VT, separators=(',', ':')) + '</script>', base, flags=re.S)
for a, b in [('_e30a3.png', '_tuu_t10_1.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_tuu.png'), ('_kru.png', '_tuu.png'), ('locator_18_44157', 'locator_18_22683')]:
    tuu = rep(tuu, a, b)
RT = [
 ("The pictures were redrawn on 28 December 2026 after the model was corrected. They have not yet been reviewed", "First draft for the upper Tungabhadra, drawn on 30 December 2026. The pictures have not yet been reviewed"),
 ("The pictures are for one small area near Ramdurg, Belagavi district, and for the upper Krishna basin as a whole.", "The pictures are for one small area near Attigere, Davangere taluk and district, and for the upper Tungabhadra basin as a whole."),
 ("one micro-watershed near Ramdurg. These maps", "one micro-watershed near Attigere. These maps"),
 ("Map of India with the Krishna river basin shaded and the upper Krishna darker.", "Map of India with the Krishna river basin shaded and the upper Tungabhadra darker."),
 ("The Krishna river basin, with the upper Krishna in dark blue.", "The Krishna river basin, with the upper Tungabhadra in dark blue."),
 ("Map of the Krishna basin with the upper Krishna part shaded dark", "Map of the Krishna basin with the upper Tungabhadra part shaded dark"),
 ("The upper Krishna is the part studied here: about 54,500 km² in Maharashtra, Karnataka and Goa.", "The upper Tungabhadra is the part studied here: about 28,000 km² in Karnataka."),
 ("Map of the upper Krishna basin with one small micro-watershed marked in orange.", "Map of the upper Tungabhadra basin with one small micro-watershed marked in orange."),
 ("<b>Upper Krishna.</b> It is divided into 4,515 micro-watersheds.", "<b>Upper Tungabhadra.</b> It is divided into 2,295 micro-watersheds."),
 ("Near Ramdurg, Belagavi district: about 1,700 hectares, touching Dodamangadi, Turanur, Rankalkoppa, Chinchakhandi and Ramdurg town.", "Near Attigere, Davangere district: about 1,800 hectares, touching Attigere, Kaluru, Vaderahalli, Kashipura, Ramagondanahalli and four more villages."),
 ("</i>Upper Krishna</span>", "</i>Upper Tungabhadra</span>"),
 ("Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 410 and 870 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 440 millimetres.",
  "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 520 and 1,170 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 620 millimetres."),
 ("A usual monsoon (June to October) brings about 440 mm here. The monsoons of 2018 and 2023 fell more than a quarter short: 2018 was the driest here and is the drought year on all the cards. 2023 was the driest monsoon for the upper Krishna as a whole.",
  "A usual monsoon (June to October) brings about 620 mm here. The monsoons of 2018 and 2023 fell more than a quarter short: 2018 was the driest here and is the drought year on all the cards. 2023 was the driest monsoon for the upper Tungabhadra as a whole."),
 ("Two maps of the upper Krishna with this micro-watershed ringed. Left: the rock that holds groundwater: basalt over the north and west, granite and gneiss in the south-east, bands of schist and of sandstone and limestone between. Right: usual yearly rain: highest in the hills along the western edge, lowest in the middle, 650 to 750 millimetres over most of the area.",
  "Two maps of the upper Tungabhadra with this micro-watershed ringed. Left: the rock that holds groundwater: granite and gneiss over most of the area, bands of schist, and some basalt and sandstone or limestone. Right: usual yearly rain, far the highest in the hills along the western edge."),
 ("<b>Rock and rain across the upper Krishna.</b> This micro-watershed (ringed) lies on basalt, close to where granite begins, in the drier middle of the basin. All of it is hard rock, which holds little water. The rain map is from the rainfall record the model uses; in the hills at the far western edge the true rain is much higher than it shows.",
  "<b>Rock and rain across the upper Tungabhadra.</b> This micro-watershed (ringed) lies on granite and gneiss, in the drier eastern part of the basin. All of it is hard rock, which holds little water. The rain map is from the rainfall record the model uses; the Western Ghats along the western edge get 2,000 to over 3,000 mm a year."),
 ("The account can be seen for five villages that touch this micro-watershed", "The account can be seen for nine villages that touch this micro-watershed"),
 ("<li>A town (Ramdurg) is left out of home and animal use, because towns have piped supply from elsewhere.</li>", ""),
 ("Two maps of the upper Krishna basin coloured by how much lower", "Two maps of the upper Tungabhadra basin coloured by how much lower"),
 ("A map of the whole upper Krishna basin.", "A map of the whole upper Tungabhadra basin."),
 ("falling quickly with distance. The stream brings about 280 thousand cubic metres less each year to the next micro-watershed below, and less than that further down.", "falling quickly with distance. The stream brings about 120 thousand cubic metres less each year to the next micro-watershed below, and less than that further down."),
 ("Bars for a textile unit after no drought, one drought year, two in a row and three in a row. Three droughts alone lower open wells by about 1.0 metre and borewells by about 0.3 metres; with the textile unit the totals are about 1.5 and 1.2 metres.", "Bars for a textile unit after no drought, one drought year, two in a row and three in a row, for open wells and for borewells: the droughts alone, and what the textile unit adds."),
 ("almost unchanged beyond next door. The stream brings about 70 thousand cubic metres less each year", "almost unchanged beyond next door. The stream brings about 65 thousand cubic metres less each year"),
 ("Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row. With three droughts open wells are about 1.2 metres deeper and borewells about 0.65 metres, of which the new borewells add about 0.2 and 0.4 metres.", "Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row, for open wells and for borewells: the droughts alone, and what the new borewells add."),
 ("Map of the upper Krishna basin coloured in four classes", "Map of the upper Tungabhadra basin coloured in four classes"),
 ("water here about 1 centimetre higher, neighbours unchanged, and about 17 thousand cubic metres less each year in the stream", "water here a few centimetres higher, neighbours unchanged, and about 26 thousand cubic metres less each year in the stream"),
 ("Map of the upper Krishna basin coloured by the share of added recharge", "Map of the upper Tungabhadra basin coloured by the share of added recharge"),
 ("The upper Krishna is divided into 4,515 micro-watersheds", "The upper Tungabhadra is divided into 2,295 micro-watersheds"),
 ("The picture above is for hard rock, which is almost all of the upper Krishna (all but 3 of its 4,515 micro-watersheds).", "The picture above is for hard rock, which is all of the upper Tungabhadra."),
 ("About 450 government observation wells in the upper Krishna", "About 300 government observation wells in the upper Tungabhadra"),
 ("Open wells are off by about 3.5 metres and borewells by about 6 metres for the change over a season.", "Open wells are off by about 3 metres and borewells by about 9 metres for the change over a season."),
 ("November levels now match what is measured in open wells at the middle (about 3.3 metres), but about one micro-watershed in twelve still fills to the surface in most wet years, mostly where canals and tanks feed the ground. There, depths after a good monsoon are too shallow.",
  "November levels in open wells come out at about 3.2 metres at the middle, against 3.9 metres measured, and about one micro-watershed in fifteen fills to the surface in most wet years. There, depths after a good monsoon are too shallow. In the wet hills of the Western Ghats the model lets far less groundwater drain to rivers than river gauges measure (about a fifth)."),
 ("The example is Dodamangadi in Ramdurg tehsil, which lies almost wholly inside", "The example is Attigere in Davangere taluk, which lies almost wholly inside"),
 ("Two charts for Dodamangadi village", "Two charts for Attigere village"),
 ("groundwater balance for the upper Krishna basin (model version E30a3, 29 December 2026)", "groundwater balance for the upper Tungabhadra basin (model version TUU_T10_1, 30 December 2026)"),
 ("Open-well depths were off by about 3.5 metres, and borewell depths by about 6 metres, at wells in districts the model had not seen.", "Open-well depths were off by about 3 metres, and borewell depths by about 9 metres, at wells in districts the model had not seen."),
]
for a, b in RT:
    if tuu.count(a) != 1: print('MISS TUU', tuu.count(a), a[:90]); continue
    tuu = tuu.replace(a, b)
print('TUU 1,700 ->', tuu.count('about 1,700 hectares')); tuu = tuu.replace('about 1,700 hectares', 'about 1,800 hectares')
for w in ('upper Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157'):
    left = [tuu[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', tuu, flags=re.S))]
    if left: print('LEFT TUU', w, len(left), left[:6])
facts_tuu = '<script type="application/json" id="facts">' + json.dumps(json.load(open(DT + 'card_facts_TUU_T10_1_18_22683.json')), separators=(',', ':')) + '</script>'

# ---- Upper Tapi (TAU_U4_3, 30 Dec 2026): built from the Krishna page with the Bhima list's source strings; borewells withheld
DA = '/mnt/user-data/uploads/z/gw-tau/finalcap/data/processed/'
VA = json.load(open(DA + 'village_mws_view_Burhanpur.json'))
for _v in VA['villages'].values(): _v['name'] = _v['name'].title()
tau = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
             lambda m: '<script type="application/json" id="vm-data">' + json.dumps(VA, separators=(',', ':')) + '</script>', base, flags=re.S)
for a, b in [('_e30a3.png', '_tau_u4_3.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_tau.png'), ('_kru.png', '_tau.png'), ('locator_18_44157', 'locator_24_14080')]:
    tau = rep(tau, a, b)
TA = {
 0: "First draft for the upper Tapi, drawn on 30 December 2026. The pictures have not yet been reviewed",
 1: "The pictures are for one small area near Ichhapur, Burhanpur district, Madhya Pradesh, and for the upper Tapi basin as a whole.",
 2: "one micro-watershed near Ichhapur. These maps",
 3: "Map of India with the Tapi river basin shaded and the upper Tapi darker.",
 4: "The Tapi river basin, with the upper Tapi in dark blue.",
 5: "Map of the Tapi basin with the upper Tapi part shaded dark",
 6: "The upper Tapi is the part studied here: about 27,000 km² in Madhya Pradesh and Maharashtra.",
 8: "<b>Upper Tapi.</b> It is divided into 2,182 micro-watersheds.",
 9: "Near Ichhapur, Burhanpur district: about 1,800 hectares, most of it within Ichhapur village.",
 11: "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 600 and 1,120 millimetres. The monsoon of 2018 was the driest, about a quarter below the average monsoon of about 770 millimetres.",
 12: "A usual monsoon (June to October) brings about 770 mm here. The monsoon of 2018 was the driest here, about a quarter below usual, and is the drought year on all the cards. It was also a dry monsoon for the upper Tapi as a whole.",
 13: "Two maps of the upper Tapi with this micro-watershed ringed. Left: the rock that holds groundwater: basalt over most of the area and alluvium along the river. Right: usual yearly rain in four classes.",
 14: "<b>Rock and rain across the upper Tapi.</b> Most of the upper Tapi lies on basalt, a hard rock which holds little water; along the river the ground is alluvium, which holds more. This micro-watershed (ringed) lies on basalt and gets about 870 mm of rain in a usual year. The rain map is from the rain-gauge record the model uses.",
 15: "The account can be seen for the villages that touch this micro-watershed (here one, Ichhapur)",
}
TB = {
 "which is all of the upper Bhima": "The picture above is for hard rock, which is about two-thirds of the upper Tapi. The rest is alluvium along the river, which the model keeps as a single store.",
 "About 355 government observation wells": "About 180 government observation wells in the upper Tapi",
 "Open wells are off by about 3 metres and borewells by about 7 metres for the change": "Open wells are off by about 4 metres and borewells by about 5 metres for the change over a season.",
 "November levels in open wells come out at about 3.0": "November levels in open wells come out at about 6.0 metres at the middle, against 5.8 metres measured. No river gauge in the upper Tapi was usable, so how much groundwater drains to rivers rests on what the Krishna's rivers taught the model.",
 "Borewell numbers are withheld for the upper Bhima": "Borewell numbers are withheld for the upper Tapi: checked against the 11 borewell stations it had not seen, the model did no better than assuming no change.",
 "do not use the borewell line for the upper Bhima": "<li>Borewells: do not use the borewell line for the upper Tapi. The model showed no skill on borewells it had not seen.</li>",
 "The example is Bavi in Ashti tehsil": "The example is Ichhapur in Burhanpur tehsil, about two-fifths of which lies inside",
 "Two charts for Bavi village": "Two charts for Ichhapur village",
 "model version BHU_B10_3": "groundwater balance for the upper Tapi basin (model version TAU_U4_3, 30 December 2026)",
 "Open-well depths were off by about 3 metres, and borewell depths by about 7 metres": "Open-well depths were off by about 4 metres, and borewell depths by about 5 metres, at wells in districts the model had not seen.",
}
for i, (a, b) in enumerate(R):
    if a == b: continue
    t = TA.get(i)
    if t is None:
        hit = [v for k, v in TB.items() if k in b]
        t = hit[0] if hit else b.replace('upper Bhima', 'upper Tapi').replace('Upper Bhima', 'Upper Tapi')
    if 'Bhima' in t or 'Bavi' in t or 'Ashti' in t: print('TAU text still Bhima', i, t[:80])
    if tau.count(a) != 1: print('MISS TAU', tau.count(a), a[:90]); continue
    tau = tau.replace(a, t)
WITHA = ("<b>Do not use the borewell numbers on this card.</b> In the upper Tapi the model was checked against 11 borewell stations it had not seen "
         "and did no better than assuming no change. Read the open-well part only.")
tau = rep(tau, "The borewell numbers are a typical change for an area of this kind. The model was tested on borewells it had never seen, and it could not tell which borewell or which year changes more. Do not read the number as the level in your own borewell.", WITHA, 3)
tau = rep(tau, "<li>The real fall is likely to be larger than shown.", "<li><b>Do not use this picture for the upper Tapi yet.</b> It is drawn for borewells, where the model showed no skill here: at this micro-watershed it even shows borewells slightly shallower after droughts, which cannot be right.</li><li>The real fall is likely to be larger than shown.", 1)
tau = re.sub(r'<span data-t="In this example the works raise the level[^"]*">.*?</span>', "In this example the sugarcane lowers open wells by about two metres over the years, and the works raise the level by about ten centimetres. Works of this size do not make up for a crop change of this size.", tau, count=1, flags=re.S)
tau = tau.replace('about 1,700 hectares', 'about 1,800 hectares').replace('Krishna basin', 'Tapi basin')
for w in ('Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157', 'Bhima'):
    left = [tau[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', tau, flags=re.S))]
    if left: print('LEFT TAU', w, len(left), left[:6])
facts_tau = '<script type="application/json" id="facts">' + json.dumps(json.load(open(DA + 'card_facts_TAU_U4_3_24_14080.json')), separators=(',', ':')) + '</script>'

# ---- further basins with borewells withheld: one function, built from the Krishna page with the Bhima list's sources
def mk_withheld(key, pairs, vm_path, TA, TB, with_txt, u3_txt, cane_txt, river, hectares, facts_path):
    V = json.load(open(vm_path))
    for _v in V['villages'].values(): _v['name'] = _v['name'].title()
    x = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
               lambda m: '<script type="application/json" id="vm-data">' + json.dumps(V, separators=(',', ':')) + '</script>', base, flags=re.S)
    for a, b in pairs: x = rep(x, a, b)
    for i, (a, b) in enumerate(R):
        if a == b: continue
        t = TA.get(i)
        if t is None:
            hit = [v for k, v in TB.items() if k in b]
            t = hit[0] if hit else b.replace('upper Bhima', 'upper ' + river).replace('Upper Bhima', 'Upper ' + river)
        if 'Bhima' in t or 'Bavi' in t or 'Ashti' in t: print('text still Bhima', key, i, t[:80])
        if x.count(a) != 1: print('MISS', key, x.count(a), a[:90]); continue
        x = x.replace(a, t)
    x = rep(x, "The borewell numbers are a typical change for an area of this kind. The model was tested on borewells it had never seen, and it could not tell which borewell or which year changes more. Do not read the number as the level in your own borewell.", with_txt, 3)
    x = rep(x, "<li>The real fall is likely to be larger than shown.", "<li>" + u3_txt + "</li><li>The real fall is likely to be larger than shown.", 1)
    x = re.sub(r'<span data-t="In this example the works raise the level[^"]*">.*?</span>', cane_txt, x, count=1, flags=re.S)
    x = x.replace('about 1,700 hectares', hectares).replace('Krishna basin', river + ' basin')
    for w in ('Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157', 'Bhima'):
        left = [x[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', x, flags=re.S))]
        if left: print('LEFT', key, w, len(left), left[:4])
    return x + '<script type="application/json" id="facts">' + json.dumps(json.load(open(facts_path)), separators=(',', ':')) + '</script>'

DC = '/mnt/user-data/uploads/z/gw-cau/finalcap/data/processed/'
cau_all = mk_withheld('cau',
 [('_e30a3.png', '_cau_e2_2.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_cau.png'), ('_kru.png', '_cau.png'), ('locator_18_44157', 'locator_1_5145')],
 DC + 'village_mws_view_Channarayapatna.json',
 {0: "First draft for the upper Cauvery, drawn on 30 December 2026. The pictures have not yet been reviewed",
  1: "The pictures are for one small area near Doddaganni, Channarayapatna taluk, Hassan district, and for the upper Cauvery basin as a whole.",
  2: "one micro-watershed near Doddaganni. These maps",
  3: "Map of India with the Cauvery river basin shaded and the upper Cauvery darker.",
  4: "The Cauvery river basin, with the upper Cauvery in dark blue.",
  5: "Map of the Cauvery basin with the upper Cauvery part shaded dark",
  6: "The upper Cauvery is the part studied here: about 10,800 km² in Karnataka.",
  8: "<b>Upper Cauvery.</b> It is divided into 894 micro-watersheds.",
  9: "Near Doddaganni, Hassan district: about 1,700 hectares, touching Doddaganni, Gullahalli, Nallur, Noranakki and five more villages.",
  11: "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 720 and 1,430 millimetres. The monsoon of 2023 was the driest, about a third below the average monsoon of about 640 millimetres.",
  12: "A usual monsoon (June to October) brings about 640 mm here. The monsoon of 2023 was the driest here, about a third below usual, and is the drought year on all the cards. It was also the driest monsoon of these years for the upper Cauvery as a whole.",
  13: "Two maps of the upper Cauvery with this micro-watershed ringed. Left: the rock that holds groundwater: granite and gneiss almost everywhere. Right: usual yearly rain in classes, highest in the Western Ghats along the western edge.",
  14: "<b>Rock and rain across the upper Cauvery.</b> Almost all of the upper Cauvery lies on granite and gneiss, hard rocks which hold little water. Rain is highest in the Western Ghats along the western edge. This micro-watershed (ringed) gets about 1,000 mm in a usual year by the rain-gauge record the model uses, read here at the nearest grid point. That record looks too wet around Hassan and Channarayapatna: the long-term normal for this taluk is about 700 mm.",
  15: "The account can be seen for nine villages that touch this micro-watershed"},
 {"which is all of the upper Bhima": "The picture above is for hard rock, which is all of the upper Cauvery.",
  "About 355 government observation wells": "About 245 government observation wells in the upper Cauvery",
  "Open wells are off by about 3 metres and borewells by about 7 metres for the change": "Open wells are off by about 3 metres and borewells by about 7 metres for the change over a season.",
  "November levels in open wells come out at about 3.0": "November levels in open wells come out at about 4.4 metres at the middle, against 5.1 metres measured. In the Western Ghats the model lets less groundwater drain to rivers than river gauges measure (about a third). The rain record used looks too wet around Hassan and Channarayapatna, so recharge there may be overstated.",
  "Borewell numbers are withheld for the upper Bhima": "Borewell numbers are withheld for the upper Cauvery: checked against 41 borewell stations it had not seen, the model's changes ran in the wrong direction in both seasons.",
  "do not use the borewell line for the upper Bhima": "<li>Borewells: do not use the borewell line for the upper Cauvery. At borewells it had not seen, the model's changes ran in the wrong direction.</li>",
  "The example is Bavi in Ashti tehsil": "The example is Doddaganni in Channarayapatna taluk, most of which lies inside",
  "Two charts for Bavi village": "Two charts for Doddaganni village",
  "model version BHU_B10_3": "groundwater balance for the upper Cauvery basin (model version CAU_E2_2, 30 December 2026)",
  "Open-well depths were off by about 3 metres, and borewell depths by about 7 metres": "Open-well depths were off by about 3 metres, and borewell depths by about 7 metres, at wells in districts the model had not seen."},
 "<b>Do not use the borewell numbers on this card.</b> In the upper Cauvery the model was checked against 41 borewell stations it had not seen, and its changes ran in the wrong direction. Read the open-well part only.",
 "<b>Do not use this picture for the upper Cauvery yet.</b> It is drawn for borewells, and at borewells it had not seen the model's changes ran in the wrong direction.",
 "In this example the sugarcane lowers open wells by about a metre and a half over the years, and the works raise the level by about fifteen centimetres. Works of this size do not make up for a crop change of this size.",
 'Cauvery', 'about 1,700 hectares', DC + 'card_facts_CAU_E2_2_1_5145.json')

# ---- Upper Mahanadi (MAU_T1_2, 2 Jan 2027, fit on the CGWB table with split rows merged; first MAU_S9_3, 31 Dec 2026): built from the Krishna page; the example lies in sedimentary rock, which
# the model runs with ONE groundwater store, so open wells and borewells get one answer (card facts: one_store)
DM = '/mnt/user-data/uploads/z/gw-mau/finalcap/data/processed/'
VM = json.load(open(DM + 'village_mws_view_Patan.json'))
for _v in VM['villages'].values(): _v['name'] = _v['name'].title()
mau = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
             lambda m: '<script type="application/json" id="vm-data">' + json.dumps(VM, separators=(',', ':')) + '</script>', base, flags=re.S)
for a, b in [('_e30a3.png', '_mau_t1_2.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_mau.png'), ('_kru.png', '_mau.png'), ('locator_18_44157', 'locator_5_42048')]:
    mau = rep(mau, a, b)
ONE = "In this kind of rock (sandstone, limestone and shale) the model keeps one body of groundwater, so open wells and borewells get one answer. "
RM = [
 ("The pictures were redrawn on 28 December 2026 after the model was corrected. They have not yet been reviewed", "Redrawn for the upper Mahanadi on 2 January 2027, after a fault in how the official recharge figures were read was corrected. The pictures have not yet been reviewed"),
 ("The pictures are for one small area near Ramdurg, Belagavi district, and for the upper Krishna basin as a whole.", "The pictures are for one small area near Matang, Patan tehsil, Durg district, Chhattisgarh, and for the upper Mahanadi basin as a whole."),
 ("one micro-watershed near Ramdurg. These maps", "one micro-watershed near Matang. These maps"),
 ("Map of India with the Krishna river basin shaded and the upper Krishna darker.", "Map of India with the Mahanadi river basin shaded and the upper Mahanadi darker."),
 ("The Krishna river basin, with the upper Krishna in dark blue.", "The Mahanadi river basin, with the upper Mahanadi in dark blue."),
 ("Map of the Krishna basin with the upper Krishna part shaded dark", "Map of the Mahanadi basin with the upper Mahanadi part shaded dark"),
 ("The upper Krishna is the part studied here: about 54,500 km² in Maharashtra, Karnataka and Goa.", "The upper Mahanadi is the part studied here: about 27,400 km² in Chhattisgarh."),
 ("Map of the upper Krishna basin with one small micro-watershed marked in orange.", "Map of the upper Mahanadi basin with one small micro-watershed marked in orange."),
 ("<b>Upper Krishna.</b> It is divided into 4,515 micro-watersheds.", "<b>Upper Mahanadi.</b> It is divided into 2,389 micro-watersheds; 44 more in Janjgir-Champa are left out because their data are missing."),
 ("Near Ramdurg, Belagavi district: about 1,700 hectares, touching Dodamangadi, Turanur, Rankalkoppa, Chinchakhandi and Ramdurg town.", "Near Matang, Durg district: about 1,700 hectares, touching Matang, Santra, Fekari, Marra and three more villages."),
 ("</i>Upper Krishna</span>", "</i>Upper Mahanadi</span>"),
 ("Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 410 and 870 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 440 millimetres.",
  "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 800 and 1,500 millimetres. The monsoon of 2021 was the driest of 2018 to 2024, about 19 per cent below the average monsoon of about 1,060 millimetres."),
 ("A usual monsoon (June to October) brings about 440 mm here. The monsoons of 2018 and 2023 fell more than a quarter short: 2018 was the driest here and is the drought year on all the cards. 2023 was the driest monsoon for the upper Krishna as a whole.",
  "A usual monsoon (June to October) brings about 1,060 mm here. The monsoon of 2021 was the driest of 2018 to 2024, about 19 per cent below usual, and is the drought year on all the cards: a mild drought. The year 2017 is left out because its June rain is missing from the data the model runs on."),
 ("Two maps of the upper Krishna with this micro-watershed ringed. Left: the rock that holds groundwater: basalt over the north and west, granite and gneiss in the south-east, bands of schist and of sandstone and limestone between. Right: usual yearly rain: highest in the hills along the western edge, lowest in the middle, 650 to 750 millimetres over most of the area.",
  "Two maps of the upper Mahanadi with this micro-watershed ringed. Left: the rock that holds groundwater: sandstone, limestone and shale over the middle, granite and gneiss in the north and the south-west, a band of schist along the western edge. Right: usual yearly rain, over 1,000 millimetres everywhere."),
 ("<b>Rock and rain across the upper Krishna.</b> This micro-watershed (ringed) lies on basalt, close to where granite begins, in the drier middle of the basin. All of it is hard rock, which holds little water. The rain map is from the rainfall record the model uses; in the hills at the far western edge the true rain is much higher than it shows.",
  "<b>Rock and rain across the upper Mahanadi.</b> This micro-watershed (ringed) lies on sandstone, limestone and shale, which cover about two-thirds of the upper Mahanadi; the rest is granite, gneiss and schist. Rain is over 1,000 mm a year everywhere. The rain map is from the rain-gauge record of the India Meteorological Department, which the model uses."),
 ("The account can be seen for five villages that touch this micro-watershed", "The account can be seen for seven villages that touch this micro-watershed"),
 ("<li>A town (Ramdurg) is left out of home and animal use, because towns have piped supply from elsewhere.</li>", ""),
 ("Two maps of the upper Krishna basin coloured by how much lower", "Two maps of the upper Mahanadi basin coloured by how much lower"),
 ("A map of the whole upper Krishna basin.", "A map of the whole upper Mahanadi basin."),
 ("falling quickly with distance. The stream brings about 280 thousand cubic metres less each year to the next micro-watershed below, and less than that further down.", "falling quickly with distance. The stream brings about 140 thousand cubic metres less each year to the next micro-watershed below, and less than that further down."),
 ("Bars for a textile unit after no drought, one drought year, two in a row and three in a row. Three droughts alone lower open wells by about 1.0 metre and borewells by about 0.3 metres; with the textile unit the totals are about 1.5 and 1.2 metres.", "Bars for a textile unit after no drought, one drought year, two in a row and three in a row: the fall of the water level from the droughts alone, and what the textile unit adds."),
 ("almost unchanged beyond next door. The stream brings about 70 thousand cubic metres less each year", "almost unchanged beyond next door. The stream brings about 40 thousand cubic metres less each year"),
 ("Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row. With three droughts open wells are about 1.2 metres deeper and borewells about 0.65 metres, of which the new borewells add about 0.2 and 0.4 metres.", "Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row: the fall of the water level from the droughts alone, and what the new borewells add."),
 ("Map of the upper Krishna basin coloured in four classes", "Map of the upper Mahanadi basin coloured in four classes"),
 ("water here about 1 centimetre higher, neighbours unchanged, and about 17 thousand cubic metres less each year in the stream", "water here about 14 centimetres higher, neighbours almost unchanged, and about 28 thousand cubic metres less each year in the stream"),
 ("Map of the upper Krishna basin coloured by the share of added recharge", "Map of the upper Mahanadi basin coloured by the share of added recharge"),
 ("The upper Krishna is divided into 4,515 micro-watersheds", "The upper Mahanadi is divided into 2,389 micro-watersheds"),
 ("The picture above is for hard rock, which is almost all of the upper Krishna (all but 3 of its 4,515 micro-watersheds).", "The picture above is for granite, gneiss and schist, about a third of the upper Mahanadi. In the sandstone, limestone and shale of the other two-thirds, where this micro-watershed lies, the model keeps one body of groundwater that open wells and borewells share."),
 ("About 450 government observation wells in the upper Krishna", "About 650 government observation wells in the upper Mahanadi"),
 ("Open wells are off by about 3.5 metres and borewells by about 6 metres for the change over a season.", "Open wells are off by about 4 metres and borewells by about 8 metres for the change over a season. At borewells the model had never seen it got the direction of the seasonal change right, but only about a fifth of its size."),
 ("November levels now match what is measured in open wells at the middle (about 3.3 metres), but about one micro-watershed in twelve still fills to the surface in most wet years, mostly where canals and tanks feed the ground. There, depths after a good monsoon are too shallow.",
  "November levels in open wells come out at about 4.6 metres at the middle, against 3.2 metres measured, so the model is too deep after the monsoon; at the same time it puts more places within a metre of the surface than the wells show. In the band of schist along the western edge the model's deep groundwater rises faster than is believable."),
 ("The example is Dodamangadi in Ramdurg tehsil, which lies almost wholly inside", "The example is Matang in Patan tehsil, most of which lies inside"),
 ("Two charts for Dodamangadi village", "Two charts for Matang village"),
 ("groundwater balance for the upper Krishna basin (model version E30a3, 29 December 2026)", "groundwater balance for the upper Mahanadi basin (model version MAU_T1_2, 2 January 2027)"),
 ("Open-well depths were off by about 3.5 metres, and borewell depths by about 6 metres, at wells in districts the model had not seen.", "Open-well depths were off by about 4 metres, and borewell depths by about 8 metres, at wells in districts the model had not seen."),
]
for a, b in RM:
    if mau.count(a) != 1: print('MISS MAU', mau.count(a), a[:90]); continue
    mau = mau.replace(a, b)
_bw = "The borewell numbers are a typical change for an area of this kind. The model was tested on borewells it had never seen, and it could not tell which borewell or which year changes more. Do not read the number as the level in your own borewell."
print('MAU borewell caveats', mau.count(_bw))
mau = mau.replace(_bw, ONE + "Tested on borewells it had never seen, the model got the direction of the seasonal change right but only about a fifth of its size, and it could not tell which borewell or which year changes more. Do not read the number as the level in your own well.")
print('MAU 1,700 ->', mau.count('about 1,700 hectares'))
mau = mau.replace('Krishna basin', 'Mahanadi basin')
for _a, _b, _n in [("Blue is open wells, red is borewells.", "The line is the one water level that open wells and borewells share here.", 1),
                   ("becomes over the years, for open wells and for borewells.", "becomes over the years.", 1),
                   (" Left, open wells; right, borewells.", "", 3),
                   ("then the monsoon of 2018, the driest here, is put in once", "then the monsoon of 2021, the driest here, is put in once", 1),
                   ("Then this area's own driest monsoon on record, 2018, is put in once", "Then this area's own driest monsoon on record, 2021, is put in once more", 1),
                   ("A failed monsoon here means one like 2018, the driest here of the years on record, and it is compared with a monsoon like 2017, the nearest to usual.", "A failed monsoon here means one like 2021, the driest here of 2018 to 2024, and it is compared with a monsoon like 2020, the nearest to usual.", 1),
                   ("one line for open wells and one for borewells, each with a shaded range.", "one line for the water level that open wells and borewells share, with a shaded range.", 1),
                   ("lowers the borewell level", "lowers the water level", None),
                   ("The slow fall of the borewell level over many years", "The slow fall of the water level over many years", 1)]:
    if _n is not None and mau.count(_a) != _n: print('MISS MAU one-store', mau.count(_a), _a)
    mau = mau.replace(_a, _b)
for w in ('upper Krishna', 'Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157'):
    left = [mau[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', mau, flags=re.S))]
    if left: print('LEFT MAU', w, len(left), left[:6])
facts_mau = '<script type="application/json" id="facts">' + json.dumps(json.load(open(DM + 'card_facts_MAU_T1_2_5_42048.json')), separators=(',', ':')) + '</script>'

# ---- Gomti (Ganga basin; 1 Jan 2027): alluvium, one groundwater store everywhere; adopted fit GOM_A4_1 under the
# absolute storage band with two stated caveats (user, 31 Dec 23:21). Built like the Mahanadi from `base`.
DG = '/mnt/user-data/uploads/z/gw-gom/finalcap/data/processed/'   # 2 Jan 2027: refit GOM_F2_2 on the corrected CGWB table (RO_NM_BLANK=skip)
VG = json.load(open(DG + 'village_mws_view_Hardoi.json'))
for _v in VG['villages'].values(): _v['name'] = _v['name'].title()
gom = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
             lambda m: '<script type="application/json" id="vm-data">' + json.dumps(VG, separators=(',', ':')) + '</script>', base, flags=re.S)
for a, b in [('_e30a3.png', '_gom_f2_2.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_gom.png'), ('_kru.png', '_gom.png'), ('locator_18_44157', 'locator_12_275880')]:
    gom = rep(gom, a, b)
ONEG = "In alluvium (river-laid sand, silt and clay) the model keeps one body of groundwater, so open wells and borewells get one answer. "
GM = dict([
 (RM[0][0], "Redrawn for the Gomti on 2 January 2027, after a fault in how the official figures for canal and other recharge were read was corrected. The pictures have not yet been reviewed"),
 (RM[1][0], "The pictures are for one small area near Gonda Rao, Hardoi tehsil, Hardoi district, Uttar Pradesh, and for the Gomti basin as a whole."),
 (RM[2][0], "one micro-watershed near Gonda Rao. These maps"),
 (RM[3][0], "Map of India with the Ganga river basin shaded and the Gomti darker."),
 (RM[4][0], "The Ganga river basin, with the Gomti in dark blue."),
 (RM[5][0], "Map of the Ganga basin with the Gomti part shaded dark"),
 (RM[6][0], "The Gomti is the part studied here: about 28,800 km² in Uttar Pradesh."),
 (RM[7][0], "Map of the Gomti basin with one small micro-watershed marked in orange."),
 (RM[8][0], "<b>Gomti.</b> It is divided into 2,343 micro-watersheds; 43 more in Pratapgarh are left out because their data are missing."),
 (RM[9][0], "Near Gonda Rao, Hardoi district: about 980 hectares, touching Gonda Rao, Katka, Hunsepur, Dighiya and six more villages."),
 (RM[10][0], "</i>Gomti</span>"),
 (RM[11][0], "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 570 and 1,010 millimetres. The monsoon of 2024 was the driest of 2018 to 2024, about a quarter below the average monsoon of about 720 millimetres."),
 (RM[12][0], "A usual monsoon (June to October) brings about 720 mm here. The monsoon of 2024 was the driest of 2018 to 2024, about a quarter below usual, and is the drought year on all the cards. The year 2017 is left out because its June rain is missing from the data the model runs on."),
 (RM[13][0], "Two maps of the Gomti with this micro-watershed ringed. Left: the rock that holds groundwater: alluvium everywhere. Right: usual yearly rain, between about 660 and 910 millimetres, about 750 over most of the area."),
 (RM[14][0], "<b>Rock and rain across the Gomti.</b> All of the Gomti lies on alluvium: sand, silt and clay laid down by rivers, which holds far more water than hard rock. This micro-watershed (ringed) gets about 740 mm of rain in a usual year, close to the middle for the basin. The rain map is from the rain-gauge record of the India Meteorological Department, which the model uses."),
 (RM[15][0], "The account can be seen for ten villages that touch this micro-watershed"),
 (RM[16][0], ""),
 (RM[17][0], "Two maps of the Gomti basin coloured by how much lower"),
 (RM[18][0], "A map of the whole Gomti basin."),
 (RM[19][0], "falling quickly with distance. The stream brings about 340 thousand cubic metres less each year to the next micro-watershed below, and less than that further down."),
 (RM[20][0], RM[20][1]),
 (RM[21][0], "almost unchanged beyond next door. The stream brings about 930 thousand cubic metres less each year"),
 (RM[22][0], RM[22][1]),
 (RM[23][0], "Map of the Gomti basin coloured in four classes"),
 (RM[24][0], "water here about 2 centimetres higher, neighbours unchanged, and about 17 thousand cubic metres less each year in the stream"),
 (RM[25][0], "Map of the Gomti basin coloured by the share of added recharge"),
 (RM[26][0], "The Gomti is divided into 2,343 micro-watersheds"),
 (RM[27][0], "The picture above is for hard rock. All of the Gomti lies on alluvium, where the model keeps one body of groundwater that open wells and borewells share."),
 (RM[28][0], "About 170 government observation wells in the Gomti"),
 (RM[29][0], "Open wells are off by about 1.5 metres for the change over a season. Only 7 deep wells were there, too few to judge borewells apart."),
 (RM[30][0], "November levels in open wells come out at about 3.1 metres at the middle, against 3.6 metres measured. Three things do not fit. Satellites show the ground gaining a little water over 2019 to 2024, while the model has it losing some. The model takes about one and a half times the official estimate of recharge from rain; it was nearly twice until a fault in how the official figures for canal and other recharge were read was corrected on 2 January 2027. And it drains two to three times as much groundwater to the river as the Gomti is measured to carry in the dry season. Well readings here stop in 2022."),
 (RM[31][0], "The example is Gonda Rao in Hardoi tehsil, which touches"),
 (RM[32][0], "Two charts for Gonda Rao village"),
 (RM[33][0], "groundwater balance for the Gomti basin (model version GOM_F2_2, 2 January 2027)"),
 (RM[34][0], "Open-well depths were off by about 1.5 metres at wells in districts the model had not seen."),
])
assert len(RM) == 35, len(RM)
for a, b in GM.items():
    if gom.count(a) != 1: print('MISS GOM', gom.count(a), a[:90]); continue
    gom = gom.replace(a, b)
print('GOM borewell caveats', gom.count(_bw))
gom = gom.replace(_bw, ONEG + "On the 12 borewell stations it had never seen, the model did little better than assuming no change. Do not read the number as the level in your own well.")
gom = gom.replace('about 1,700 hectares', 'about 980 hectares').replace('Krishna basin', 'Ganga basin')
for _a, _b, _n in [("Blue is open wells, red is borewells.", "The line is the one water level that open wells and borewells share here.", 1),
                   ("becomes over the years, for open wells and for borewells.", "becomes over the years.", 1),
                   (" Left, open wells; right, borewells.", "", 3),
                   ("then the monsoon of 2018, the driest here, is put in once", "then the monsoon of 2024, the driest here, is put in once", 1),
                   ("Then this area's own driest monsoon on record, 2018, is put in once", "Then this area's own driest monsoon on record, 2024, is put in once more", 1),
                   ("A failed monsoon here means one like 2018, the driest here of the years on record, and it is compared with a monsoon like 2017, the nearest to usual.", "A failed monsoon here means one like 2024, the driest here of 2018 to 2024, and it is compared with a monsoon like 2020, the nearest to usual.", 1),
                   ("one line for open wells and one for borewells, each with a shaded range.", "one line for the water level that open wells and borewells share, with a shaded range.", 1),
                   ("lowers the borewell level", "lowers the water level", None),
                   ("The slow fall of the borewell level over many years", "The slow fall of the water level over many years", 1)]:
    if _n is not None and gom.count(_a) != _n: print('MISS GOM one-store', gom.count(_a), _a)
    gom = gom.replace(_a, _b)
for w in ('upper Krishna', 'Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157', 'Mahanadi', 'Matang'):
    left = [gom[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', gom, flags=re.S))]
    if left: print('LEFT GOM', w, len(left), left[:6])
_fg = json.load(open(DG + 'card_facts_GOM_F2_2_12_275880.json')); _fg['facts']['one_store'] = True   # alluvium: one store (the facts script flags only one-store rock)
facts_gom = '<script type="application/json" id="facts">' + json.dumps(_fg, separators=(',', ':')) + '</script>'

# ---- Middle Ganga (sub-basin UGO, "Upstream of Gomti Confluence to Muzaffarnagar"; 1 Jan 2027): 96% alluvium (one
# store); adopted fit UGO_A4_1 under the approved fallback (absolute storage band, caveats as the Gomti).
def alluvium_tab(vm_path, pairs, texts, bw_txt, hectares, basin, dry, normal, facts_path, tag):
    V = json.load(open(vm_path))
    for _v in V['villages'].values(): _v['name'] = _v['name'].title()
    x = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
               lambda m: '<script type="application/json" id="vm-data">' + json.dumps(V, separators=(',', ':')) + '</script>', base, flags=re.S)
    for a, b in pairs: x = rep(x, a, b)
    assert len(texts) == len(RM) == 35
    for (a, _), b in zip(RM, texts):
        if b is None: b = _
        if x.count(a) != 1: print('MISS', tag, x.count(a), a[:90]); continue
        x = x.replace(a, b)
    print(tag, 'borewell caveats', x.count(_bw))
    x = x.replace(_bw, ONEG + bw_txt)
    x = x.replace('about 1,700 hectares', hectares).replace('Krishna basin', basin + ' basin')
    for _a, _b, _n in [("Blue is open wells, red is borewells.", "The line is the one water level that open wells and borewells share here.", 1),
                       ("becomes over the years, for open wells and for borewells.", "becomes over the years.", 1),
                       (" Left, open wells; right, borewells.", "", 3),
                       ("then the monsoon of 2018, the driest here, is put in once", "then the monsoon of %d, the driest here, is put in once" % dry, 1),
                       ("Then this area's own driest monsoon on record, 2018, is put in once", "Then this area's own driest monsoon on record, %d, is put in once more" % dry, 1),
                       ("A failed monsoon here means one like 2018, the driest here of the years on record, and it is compared with a monsoon like 2017, the nearest to usual.", "A failed monsoon here means one like %d, the driest here of 2018 to 2024, and it is compared with a monsoon like %d, the nearest to usual." % (dry, normal), 1),
                       ("one line for open wells and one for borewells, each with a shaded range.", "one line for the water level that open wells and borewells share, with a shaded range.", 1),
                       ("lowers the borewell level", "lowers the water level", None),
                       ("The slow fall of the borewell level over many years", "The slow fall of the water level over many years", 1)]:
        if _n is not None and x.count(_a) != _n: print('MISS one-store', tag, x.count(_a), _a)
        x = x.replace(_a, _b)
    for w in ('upper Krishna', 'Krishna', 'Ramdurg', 'Dodamangadi', 'Belagavi', '4,515', 'e30a3', 'E30a3', '18_44157', 'Mahanadi', 'Matang', 'Gomti basin'):
        left = [x[max(0, m.start()-70):m.start()+50] for m in re.finditer(w, re.sub(r'<script type="application/json" id="vm-data">.*?</script>', '', x, flags=re.S))]
        if left: print('LEFT', tag, w, len(left), left[:6])
    f = json.load(open(facts_path)); f['facts']['one_store'] = True
    return x + '<script type="application/json" id="facts">' + json.dumps(f, separators=(',', ':')) + '</script>'
DU = '/mnt/user-data/uploads/z/gw-ugo/final/data/processed/'
DU4 = '/mnt/user-data/uploads/z/gw-ugo/finalcap/data/processed/'   # 2 Jan 2027: refit UGO_F4_1 (two stores) on the corrected CGWB table
# 1 Jan 2027 (user, 19:38): the middle Ganga moves to the two-store fit UGO_B4_1 (shallow and deep alluvium, family
# UGO_B4_2 and UGO_Fs4). Borewell answers stay withheld: on borewell stations it had not seen the model scored -0.10.
ugo_all = mk_withheld('ugo',
 [('_e30a3.png', '_ugo_f4_1.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_ugo.png'), ('_kru.png', '_ugo.png'), ('locator_18_44157', 'locator_12_233512')],
 DU4 + 'village_mws_view_Hadiya.json',
 {0: "Redrawn for the middle Ganga on 2 January 2027, with shallow and deep groundwater kept apart and after a fault in how the official figures for canal and other recharge were read was corrected. The pictures have not yet been reviewed",
  1: "The pictures are for one small area near Mamarkha, Hadiya tehsil, Prayagraj district, Uttar Pradesh, and for the middle Ganga as a whole: the land draining to the Ganga from Muzaffarnagar down to where the Gomti joins.",
  2: "one micro-watershed near Mamarkha. These maps",
  3: "Map of India with the Ganga river basin shaded and the middle Ganga darker.",
  4: "The Ganga river basin, with the middle Ganga in dark blue.",
  5: "Map of the Ganga basin with the middle Ganga part shaded dark",
  6: "The middle Ganga is the part studied here: about 27,000 km² in Uttar Pradesh, from Muzaffarnagar down to where the Gomti joins.",
  7: "Map of the middle Ganga with one small micro-watershed marked in orange.",
  8: "<b>Middle Ganga.</b> It is divided into 2,271 micro-watersheds.",
  9: "Near Mamarkha, Prayagraj district: about 2,600 hectares, touching Kiraon, Jaraon, Mamarkha, Sadarepur and about thirty more villages.",
  10: "</i>Middle Ganga</span>",
  11: "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 440 and 1,270 millimetres. The monsoon of 2023 was the driest of 2018 to 2024, about 30 per cent below the average monsoon of about 700 millimetres.",
  12: "A usual monsoon (June to October) brings about 700 mm here. The monsoon of 2023 was the driest of 2018 to 2024, about 30 per cent below usual, and is the drought year on all the cards. The year 2017 is left out because its June rain is missing from the data the model runs on.",
  13: "Two maps of the middle Ganga with this micro-watershed ringed. Left: the rock that holds groundwater: alluvium over nearly all of the area, with a little hard rock (schist and quartzite). Right: usual yearly rain, between about 590 and 820 millimetres.",
  14: "<b>Rock and rain across the middle Ganga.</b> About 96 in 100 micro-watersheds lie on alluvium: sand, silt and clay laid down by rivers, which holds far more water than hard rock. The rest lie on schist and quartzite. This micro-watershed (ringed) lies on alluvium and gets about 770 mm of rain in a usual year. The rain map is from the rain-gauge record of the India Meteorological Department, which the model uses.",
  15: "The account can be seen for 34 villages that touch this micro-watershed",
  16: "",
  18: "Two maps of the middle Ganga coloured by how much lower",
  19: "A map of the whole middle Ganga.",
  20: "falling quickly with distance. The stream brings about 330 thousand cubic metres less each year to the next micro-watershed below, and less than that further down.",
  21: R[21][1],
  22: "almost unchanged beyond next door. The stream brings about 100 thousand cubic metres less each year",
  23: R[23][1],
  24: "Map of the middle Ganga coloured in four classes",
  25: "water here about 1 centimetre higher, neighbours unchanged, and about 18 thousand cubic metres less each year in the stream",
  26: "Map of the middle Ganga coloured by the share of added recharge",
  27: "The middle Ganga is divided into 2,271 micro-watersheds",
  28: "The picture above is for hard rock, which is only about 4 in 100 micro-watersheds of the middle Ganga. The rest lie on alluvium. There too the model now keeps two bodies of groundwater: a shallow one that open wells reach, and a deeper one that tube wells draw on.",
  29: "About 120 government observation wells in the middle Ganga",
  30: "Open wells are off by about 2.0 metres for the change over a season, against 2.8 if no change were assumed. Deep tube wells are off by about 1.2 metres, no better than assuming no change.",
  31: "November levels in open wells come out at about 4.6 metres at the middle, against 6.5 metres measured: nearly two metres too shallow. Three things do not fit. Satellites show the ground losing a little water over 2019 to 2024, and the model has it losing several times more. The model still takes almost twice the official estimate of recharge from rain, well above what field measurements give for such ground, even after a fault in how the official figures for canal and other recharge were read was corrected on 2 January 2027. And how much groundwater drains to rivers rests on what rivers of the Krishna basin taught the model; on the Gomti next door, the one river of this plain with published flows, the same rule drains two to three times what is measured in the dry season. Well readings here stop in 2022.",
  32: "Borewell numbers are withheld for the middle Ganga: checked against 31 borewell stations it had not seen, the model did worse than assuming no change and got the direction of the seasonal change wrong. Only about 25 deep wells were there to fit it.",
  33: "<li>Borewells: do not use the borewell line for the upper Ganga. The model showed no skill on borewells it had not seen.</li>",
  34: "The example is Mamarkha in Hadiya tehsil, almost all of which lies inside",
  35: "Two charts for Mamarkha village",
  36: "groundwater balance for the middle Ganga (model version UGO_F4_1, 2 January 2027)",
  37: "Open-well depths were off by about 2.0 metres, and deep tube well depths by about 1.2 metres, at wells in districts the model had not seen."},
 {},
 "<b>Do not use the borewell numbers on this card.</b> In the middle Ganga the model was checked against borewell stations it had not seen and did worse than assuming no change. Read the open-well part only.",
 "<b>Do not use this picture for the upper Ganga yet.</b> It is drawn for borewells, where the model did worse than assuming no change, and where the versions of the model disagree: the fall after three droughts runs from about 7.2 to 10 metres across them.",
 "In this example the sugarcane lowers open wells by about 16 centimetres over the years, and the works raise the level by about one centimetre. Works of this size do not make up for a crop change of this size.",
 'Ganga', 'about 2,600 hectares', DU4 + 'card_facts_UGO_F4_1_12_233512.json')
for _w in ('upper Ganga',):
    if _w in re.sub(r'Do not use this picture for the upper Ganga yet|do not use the borewell line for the upper Ganga', '', ugo_all): print('LEFT ugo', _w)

# ---- Upper Krishna on the final fit E34a3 (30 Dec 2026); built last, the other basins are made from `base`
DK = '/mnt/user-data/uploads/z/gw-kru/finalcap/data/processed/'   # 1 Jan 2027: refit KRU_F1_3 (no direct gauge targets)
VK = json.load(open(DK + 'village_mws_view_Ramdurg.json'))
for _v in VK['villages'].values(): _v['name'] = _v['name'].title()
kru = re.sub(r'<script type="application/json" id="vm-data">.*?</script>',
             lambda m: '<script type="application/json" id="vm-data">' + json.dumps(VK, separators=(',', ':')) + '</script>', base, flags=re.S)
for a, b in [('_e30a3.png', '_kru_f1_3.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_kru.png'),
             ('fig_region_maps_kru.png', 'fig_region_maps_kru_imd.png'), ('fig_region_rain_kru.png', 'fig_region_rain_kru_imd.png')]:
    kru = rep(kru, a, b)
RK = [
 ("The pictures were redrawn on 28 December 2026 after the model was corrected.", "The pictures were redrawn on 1 January 2027 after the model was fitted again without two river gauges whose dry-season readings could not be trusted."),
 ("Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 410 and 870 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 440 millimetres.",
  "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 280 and 940 millimetres. The monsoons of 2018 and 2023 were drought monsoons, more than a quarter below the average monsoon of about 500 millimetres."),
 ("A usual monsoon (June to October) brings about 440 mm here.", "A usual monsoon (June to October) brings about 500 mm here."),
 ("Right: usual yearly rain: highest in the hills along the western edge, lowest in the middle, 650 to 750 millimetres over most of the area.", "Right: usual yearly rain: highest in the hills along the western edge, lowest in the middle."),
 ("The rain map is from the rainfall record the model uses; in the hills at the far western edge the true rain is much higher than it shows.", "The rain map is from the rain-gauge record of the India Meteorological Department, which the model uses."),
 ("The stream brings about 280 thousand cubic metres less each year to the next micro-watershed below", "The stream brings about 270 thousand cubic metres less each year to the next micro-watershed below"),
 ("Bars for a textile unit after no drought, one drought year, two in a row and three in a row. Three droughts alone lower open wells by about 1.0 metre and borewells by about 0.3 metres; with the textile unit the totals are about 1.5 and 1.2 metres.", "Bars for a textile unit after no drought, one drought year, two in a row and three in a row, for open wells and for borewells: the droughts alone, and what the textile unit adds."),
 ("Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row. With three droughts open wells are about 1.2 metres deeper and borewells about 0.65 metres, of which the new borewells add about 0.2 and 0.4 metres.", "Bars for 40 new borewells after no drought, one drought year, two in a row and three in a row, for open wells and for borewells: the droughts alone, and what the new borewells add."),
 ("water here about 1 centimetre higher, neighbours unchanged", "water here a few centimetres higher, neighbours unchanged"),
 ("Open wells are off by about 3.5 metres and borewells by about 6 metres for the change over a season.", "Open wells are off by about 3 metres and borewells by about 6 metres for the change over a season."),
 ("but about one micro-watershed in twelve still fills to the surface in most wet years, mostly where canals and tanks feed the ground.", "but about one micro-watershed in fifteen still fills to the surface in most wet years."),
 ("(model version E30a3, 29 December 2026)", "(model version KRU_F1_3, 1 January 2027)"),
 ("Open-well depths were off by about 3.5 metres, and borewell depths by about 6 metres", "Open-well depths were off by about 3 metres, and borewell depths by about 6 metres"),
]
for a, b in RK:
    if kru.count(a) != 1: print('MISS KRU', kru.count(a), a[:90]); continue
    kru = kru.replace(a, b)
for w in ('e30a3', 'E30a3', 'Being corrected', '440 mm'):
    if w in kru: print('LEFT KRU', w, kru.count(w))
facts_kru = '<script type="application/json" id="facts">' + json.dumps(json.load(open(DK + 'card_facts_KRU_F1_3_18_44157.json')), separators=(',', ':')) + '</script>'
DW = '/mnt/user-data/uploads/z/gw-wei/finalcap/data/processed/'
wei_all = mk_withheld('wei',
 [('_e30a3.png', '_wei_a2_2.png'), ('fig_uc_u3_years.png', 'fig_uc_u3_years_wei.png'), ('_kru.png', '_wei.png'), ('locator_18_44157', 'locator_4_105500')],
 DW + 'village_mws_view_Parasia.json',
 {0: "First draft for the Wainganga, drawn on 31 December 2026. The pictures have not yet been reviewed",
  1: "The pictures are for one small area near Gaigohan, Parasia tehsil, Chhindwara district, Madhya Pradesh, and for the Wainganga basin as a whole.",
  2: "one micro-watershed near Gaigohan. These maps",
  3: "Map of India with the Godavari river basin shaded and the Wainganga darker.",
  4: "The Godavari river basin, with the Wainganga in dark blue.",
  5: "Map of the Godavari basin with the Wainganga part shaded dark",
  6: "The Wainganga is the part studied here: about 51,000 km² in Maharashtra, Madhya Pradesh and Chhattisgarh.",
  8: "<b>Wainganga.</b> It is divided into 4,291 micro-watersheds.",
  9: "Near Gaigohan, Chhindwara district: about 1,100 hectares, touching Gaigohan, Sonapipari, Satnoor, Siregaon Kalan, Kosmi and Sahpani.",
  11: "Bars of the rain of each year from 2017-18 to 2024-25 in this micro-watershed, between about 710 and 1,860 millimetres. The monsoon of 2018 was the driest of 2018 to 2024, more than a third below the average monsoon of about 1,230 millimetres.",
  12: "A usual monsoon (June to October) brings about 1,230 mm here. The monsoon of 2018 was the driest of 2018 to 2024, more than a third below usual, and is the drought year on all the cards. The year 2017 is left out because its June rain is missing from the data the model runs on.",
  13: "Two maps of the Wainganga with this micro-watershed ringed. Left: the rock that holds groundwater: granite and gneiss over more than half of the area, basalt over about a fifth, and schist, sandstone and a little alluvium. Right: usual yearly rain in classes.",
  14: "<b>Rock and rain across the Wainganga.</b> More than half of the Wainganga lies on granite and gneiss and about a fifth on basalt, hard rocks which hold little water; the rest is schist, sandstone and a little alluvium. This micro-watershed (ringed) lies on granite and gneiss and gets about 1,370 mm of rain in a usual year. The rain map is from the rain-gauge record the model uses.",
  15: "The account can be seen for the six villages that touch this micro-watershed"},
 {"which is all of the upper Bhima": "The picture above is for hard rock, which is nearly all of the Wainganga. About 3 in 100 micro-watersheds lie on alluvium, which the model keeps as a single store.",
  "About 355 government observation wells": "About 290 government observation wells in the Wainganga",
  "Open wells are off by about 3 metres and borewells by about 7 metres for the change": "Open wells are off by about 3.5 metres and borewells by about 7 metres for the change over a season.",
  "November levels in open wells come out at about 3.0": "November levels in open wells come out at about 5.0 metres at the middle, against 3.4 metres measured: about a metre and a half too deep. No river gauge was used to fit the model here, so how much groundwater drains to rivers rests on what the Krishna's rivers taught the model. Canal water is not counted in the Maharashtra part, and two large reservoirs (Gosikhurd and Itiadoh) are missing from the storage records used.",
  "Borewell numbers are withheld for the upper Bhima": "Borewell numbers are withheld for the Wainganga: checked against 28 borewell stations it had not seen, the model did worse than assuming no change. Only 13 deep wells were there to fit it.",
  "do not use the borewell line for the upper Bhima": "<li>Borewells: do not use the borewell line for the upper Wainganga. The model showed no skill on borewells it had not seen.</li>",
  "The example is Bavi in Ashti tehsil": "The example is Gaigohan in Parasia tehsil, all of which lies inside",
  "Two charts for Bavi village": "Two charts for Gaigohan village",
  "model version BHU_B10_3": "groundwater balance for the Wainganga basin (model version WEI_A2_2, 31 December 2026)",
  "Open-well depths were off by about 3 metres, and borewell depths by about 7 metres": "Open-well depths were off by about 3.5 metres, and borewell depths by about 7 metres, at wells in districts the model had not seen."},
 "<b>Do not use the borewell numbers on this card.</b> In the Wainganga the model was checked against 28 borewell stations it had not seen and did worse than assuming no change. Read the open-well part only.",
 "<b>Do not use this picture for the upper Wainganga yet.</b> It is drawn for borewells, where the model did worse than assuming no change: at this micro-watershed it even shows borewells slightly shallower after droughts, which cannot be right.",
 "In this example the sugarcane lowers open wells by about a metre and a half over the years, and the works raise the level by about ten centimetres. Works of this size do not make up for a crop change of this size.",
 'Wainganga', 'about 1,100 hectares', DW + 'card_facts_WEI_A2_2_4_105500.json')
for _a, _b in [('<b>Wainganga basin.</b>', '<b>Godavari basin.</b>'), ('</i>Wainganga basin</span>', '</i>Godavari basin</span>')]:
    if wei_all.count(_a) != 1: print('MISS wei basin name', wei_all.count(_a), _a)
    wei_all = wei_all.replace(_a, _b)
BAS = [('kru', 'Upper Krishna', '598379', kru + facts_kru), ('bhu', 'Upper Bhima (first draft)', '558786', bhu + facts_bhu), ('tuu', 'Upper Tungabhadra (first draft)', '606683', tuu + facts_tuu), ('tau', 'Upper Tapi (first draft)', '506221', tau + facts_tau), ('cau', 'Upper Cauvery (first draft)', '617186', cau_all), ('mau', 'Upper Mahanadi (first draft)', '442686', mau + facts_mau), ('wei', 'Wainganga (first draft)', '494834', wei_all), ('gom', 'Gomti (first draft)', '140344', gom + facts_gom), ('ugo', 'Middle Ganga (first draft)', '162761', ugo_all)]
css = ".basins{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 14px;font:700 15px/1.2 var(--body);color:var(--muted)}.basins button{font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:8px 16px;cursor:pointer}.basins button[aria-pressed=\"true\"]{background:var(--water);border-color:var(--water);color:#fff}.basins button:focus-visible{outline:2px solid var(--water);outline-offset:2px}"
head = head.replace('</style>', css + '</style>', 1)
out = head + '<body><main id="main"></main>\n'
# ---- 31 Dec 2026 (user): no '(first draft)' on the tabs; each basin's main weaknesses stand under the title; the
# 'How it works' tab is one common text for all basins (method only), built from the Krishna text
WEAK = {
 'kru': "Borewell numbers are a typical change for an area of this kind: the model could not tell which borewell or which year changes more. In basalt with middling rainfall the open-well levels come out too shallow, and about one micro-watershed in fifteen fills to the surface in wet years.",
 'bhu': "Borewell answers are not shown: on borewells the model had never seen, its levels moved the wrong way. No river-flow records could be used here, so how much groundwater drains to streams rests on what was learnt in the upper Krishna.",
 'tuu': "Drainage of groundwater to streams in the Western Ghats comes out at about half of what river gauges show. Borewell numbers are a typical change for an area of this kind, not for a place.",
 'tau': "Borewell answers are not shown: on the 11 borewell stations the model had never seen it did no better than assuming no change. River flows here are held by dams, so no river-flow records could be used.",
 'wei': "Borewell answers are not shown: on borewells the model had never seen it did worse than assuming no change, and only 13 deep wells were there to fit it. After the monsoon its open-well level is about a metre and a half too deep at the middle. The water it says the ground gained over the years rests almost wholly on one very wet year, 2019. Canal water is not counted in the Maharashtra part, and two large reservoirs (Gosikhurd and Itiadoh) are missing from the records used. The two sister models that give the ranges sit just outside the limits set for them.",
 'cau': "Borewell answers are not shown: on borewells the model had never seen, the direction of change was wrong. Drainage to streams in the Western Ghats is about a third of what river gauges show. The rain record used is too wet around Hassan and Channarayapatna, where the example lies.",
 'ugo': "Borewell numbers are withheld: on the 31 borewell stations it had never seen the model did worse than assuming no change and got the direction of the seasonal change wrong. Open-well levels after the monsoon come out nearly two metres too shallow. Satellites show the ground losing a little water over 2019 to 2024; the model has it losing several times more. The model still takes almost twice the official estimate of recharge from rain, well above field measurements, even after a fault in how the official canal and other recharge figures were read was corrected on 2 January 2027. How much groundwater drains to rivers was learnt from rivers of the Krishna basin; on the Gomti next door the same rule drains two to three times the measured dry-season flow. Well readings stop in 2022.",
 'gom': "Three things do not fit here. Satellites show the ground gaining a little water over 2019 to 2024; the model has it losing some. The model takes about one and a half times the official estimate of recharge from rain; it was nearly twice until a fault in how the official canal and other recharge figures were read was corrected on 2 January 2027. And it drains two to three times as much groundwater to the river as the Gomti is measured to carry in the dry season. Open wells and borewells get one answer, and on borewells the model showed almost no skill. Well readings stop in 2022. The sister models that give the ranges are nearly the same as the main one, so the ranges are narrower than the real doubt.",
 'mau': "After the monsoon the model's open-well level is about 1.5 metres too deep at the middle. At borewells it had never seen it got the direction of the seasonal change right but only about a fifth of its size. In the schist along the western edge its deep groundwater rises faster than is believable. 44 micro-watersheds in Janjgir-Champa are left out because their data are missing.",
}
def panel(h, pid='p-method'):
    i = h.index('<section class="stack" id="%s"' % pid); j, d = i, 0
    for m in re.finditer(r'<section\b|</section>', h[i:]):
        d += 1 if m.group(0) == '<section' else -1
        if d == 0: j = i + m.end(); break
    return i, j
_i, _j = panel(kru); METHOD = kru[_i:_j]
for a_, b_ in [
 ("The upper Krishna is divided into 4,515 micro-watersheds, small catchments of roughly 1,000 to 2,000 hectares.", "Each river basin is divided into micro-watersheds, small catchments of roughly 1,000 to 2,000 hectares."),
 ("The picture above is for hard rock, which is almost all of the upper Krishna (all but 3 of its 4,515 micro-watersheds).", "The picture above is for hard rock (basalt, granite, gneiss, schist), which is most of the ground in the basins on this page."),
 ("Everything above the ground is counted the same way.", "Everything above the ground is counted the same way. Thick beds of sandstone, limestone and shale, as in much of the upper Mahanadi, are also counted with one groundwater store."),
 ("About 450 government observation wells in the upper Krishna", "Government observation wells of the Central Ground Water Board and the states, a few hundred in each basin"),
 ("Open wells are off by about 3 metres and borewells by about 6 metres for the change over a season.", "Open wells are off by about 3 to 4 metres and borewells by about 5 to 8 metres, depending on the basin."),
 ("It is fitted on 2017 to 2021 and asked to predict 2022 and 2023. It is off by about 3 metres.", "It is fitted on 2017 to 2021 and asked to predict 2022 and 2023. It is off by about 3 to 3.5 metres."),
 ("<li>November levels now match what is measured in open wells at the middle (about 3.3 metres), but about one micro-watershed in fifteen still fills to the surface in most wet years. There, depths after a good monsoon are too shallow.</li>", "<li>The main weaknesses found in each basin are listed under the title at the top of the page.</li>"),
 ("The example is Dodamangadi in Ramdurg tehsil, which lies almost wholly inside the micro-watershed shown on the Questions tab.", "The example is Dodamangadi village in the upper Krishna, which lies almost wholly inside one micro-watershed."),
 ("CoRE Stack, from satellites and weather data, every fortnight", "Rain from the rain gauges of the India Meteorological Department; runoff and plant water use from CoRE Stack, from satellites and weather data, every fortnight"),
]:
    if METHOD.count(a_) != 1: print('MISS METHOD', METHOD.count(a_), a_[:80])
    METHOD = METHOD.replace(a_, b_)
for w_ in ('4,515', 'Ramdurg'):
    if w_ in re.sub(r'<[^>]+>', ' ', METHOD): print('LEFT METHOD', w_, [METHOD[max(0, m.start()-60):m.start()+40] for m in re.finditer(w_, METHOD)][:4])
# 1 Jan 2027 (user: pictorial ways to explain the model): how far the family of fits agrees, card by card, all basins
_fam = ('<div class="panel prose"><h2>How far equally good versions of the model agree</h2><p>For each basin several versions of the model fit the wells about equally well. '
        'Where they give nearly the same answer, the answer does not hang on choices nobody can settle; where they differ, read the pattern and not the number. '
        'The first picture shows, for each basin\'s example and each card\'s main number, how far the versions spread in size. A tick marks the cases where they agree within 20 per cent: 33 of 63. '
        'The number of new borewells an area can take is the most agreed; the fall after three droughts and the effect of a thirstier crop are the least. '
        'In the Gomti and the middle Ganga the versions are nearly the same model, so their close agreement on water levels says little.</p>'
        '<p>The second picture asks less: do the versions at least move the same way? For every store and flow of water in the model, and every micro-watershed, '
        'it counts how often all versions rise together or fall together from one season to the next, and from one year to the next. They do in 92 to 99 cases out of 100 from season to season, '
        'and in 90 to 99 from year to year. So the versions mostly disagree about how much, not about which way. The weakest point is how much groundwater drains to streams from year to year: '
        'there the versions move the same way in only 64 to 95 cases out of 100.</p></div>\n'
        '<figure class="fig"><img src="fig_family_agreement.png" alt="A grid with nine river basins down and seven card answers across. Each cell gives the spread of that answer across the versions of the model, as a percentage. '
        'Room for new borewells agrees within 20 per cent in seven of nine basins; the fall after three droughts in two." loading="lazy"></figure>\n'
        '<figure class="fig"><img src="fig_family_direction.png" alt="Two grids with nine river basins down and twelve stores and flows of water across. Each cell gives the share of cases in which all versions of the model move that store or flow the same way, '
        'from season to season in the upper grid and from year to year in the lower one. Most cells are above 90 per cent; drainage to streams is lowest, 64 to 95 per cent from year to year." loading="lazy"></figure>\n')
# 2 Jan 2027 (user): the data timeline moves here from the Area tab, as a static section
_tl = ('<div class="panel prose"><h2>The data behind the model</h2><p>Rain, runoff and plant water use come every fortnight from July 2017, so the monsoon of 2017 lacks its June and is not used as a drought or a normal year. '
       'Well readings thin out after 2022. The model is fitted on 2017 to 2021 and then asked to predict 2022 and 2023 as a test.</p></div>\n'
       '<figure class="fig"><img class="zoom" src="fig_timeline_kru.png" alt="A chart of the kinds of data the model uses, by year from 2017 to 2026: rain, runoff and plant water use every fortnight from July 2017; land-use maps to 2024; well readings, fewer after 2022; '
       'satellite storage change from 2019 to 2024; river-gauge seasons; official block assessments from 2022; the irrigation census of 2017." loading="lazy">'
       '<figcaption><b>What is known, year by year.</b> Drawn for the upper Krishna; the other basins have the same kinds of data, with well readings that stop earlier in the Ganga plain.</figcaption></figure>\n')
assert METHOD.rstrip().endswith('</section>')
METHOD = METHOD.rstrip()[:-len('</section>')] + _fam + _tl + '</section>'

def finish(k, h):
    i, j = panel(h); h = h[:i] + METHOD + h[j:]
    m = re.search(r'<p class="lede">.*?</p>', h, flags=re.S)
    return h[:m.end()] + '\n<p class="lede" style="font-size:16px"><b>Main weaknesses here.</b> ' + WEAK[k] + '</p>' + h[m.end():]
BAS = [(k, n.replace(' (first draft)', ''), v, finish(k, h)) for k, n, v, h in BAS]
def breakeven(k, h):
    """U6 (user, 31 Dec): how many hectares of sugarcane the works make up for = 20 ha x rise from the works / fall from
    20 ha of cane, taking the effect as proportional to area. Only where borewell answers are shown (the cane fall in
    the card facts is the borewell one)."""
    if k not in ('kru', 'tuu', 'mau'): return h
    u = json.loads(re.search(r'<script type="application/json" id="facts">(.*?)</script>', h, flags=re.S).group(1))['facts']['u6']
    n = 20 * u['works_rise_m'] / u['cane_bore_fall_m']
    t = ('about %d hectares' % round(n)) if n >= 1.5 else 'about one hectare' if n >= 0.75 else 'about half a hectare' if n >= 0.4 else 'about a third of a hectare' if n >= 0.25 else 'well under a third of a hectare'
    print('U6 break-even', k, round(n, 2), t)
    m = re.search(r'To weigh supply against demand\..*?</span>', h, flags=re.S)
    return h[:m.end()] + ' Put another way, these works make up for %s of sugarcane, if the effect of each grows in step with its size.' % t + h[m.end():]
BAS = [(k, n, v, breakeven(k, h)) for k, n, v, h in BAS]
def mau_step(k, h):
    """Mahanadi (user, 31 Dec): say on the factory and crop cards why the effect jumps between years"""
    if k != 'mau': return h
    t = ('<li>The effect is about four times larger in the years when the May level is below about 5 metres (2017, 2018, 2019 and 2024 here) than in the wetter years between. '
         'Part of that is real: once the crumbly top layer has drained, the same draw lowers the level more. But the model makes the change too abruptly at one depth, so do not read much into the size of the jump.</li>')
    for cid in ('u4', 'u6'):
        i = h.index('<article class="card" id="%s">' % cid); j = h.index('<section class="care">', i); j = h.index('<ul>', j) + 4
        h = h[:j] + t + h[j:]
    return h
BAS = [(k, n, v, mau_step(k, h)) for k, n, v, h in BAS]
def block(k, h):
    """U1.1 (user, 31 Dec): a block diagram of the stores and flows of the example village; Krishna (two stores) and
    Mahanadi (one store) so far"""
    A = {'kru': ('Dodamangadi', 'soil, weathered rock holding shallow groundwater and hard rock holding deep groundwater',
                 'rain 686; held in the soil and used by plants 601; runoff 45; rain sinking to groundwater 40; seepage from stream beds, ponds, tanks and fields 13; sideways flow from neighbours 2; '
                 'leakage from shallow to deep groundwater 24 to 29; open wells 1; borewells 8; homes, animals and industry 5; drainage to the stream 21; drying up from ponds and streams 11. '
                 'Shallow groundwater gains 3 and deep groundwater 17'),
         'mau': ('Matang', 'soil and one body of groundwater in sandstone, limestone and shale',
                 'rain 1,189; held in the soil and used by plants 907; runoff 217; rain sinking to groundwater 65; seepage from stream beds, ponds, tanks and fields 106; wells for irrigation 90; '
                 'homes, animals and industry 7; drainage to the stream 76; sideways flow to neighbours 6; drying up from ponds and streams 48. Groundwater loses 7')}
    import json as _j
    for kk, f in _j.load(open('village_block_flows.json')).items():
        n0 = lambda v: ('%.0f' % v) if v >= 9.5 else ('%.1f' % v)
        d = lambda v: ('gains ' if v >= 0 else 'loses ') + n0(abs(v))
        side = ('sideways flow from neighbours ' if f['lateral'] >= 0 else 'sideways flow to neighbours ') + n0(abs(f['lateral']))
        A[kk] = (f['name'], 'soil, shallow alluvium holding shallow groundwater and deeper sand layers holding deep groundwater' if kk == 'ugo' else 'soil, weathered rock holding shallow groundwater and hard rock holding deep groundwater',
                 'rain %s; held in the soil and used by plants %s; runoff %s; rain sinking to groundwater %s; seepage from stream beds, ponds, tanks and fields %s; %s; '
                 'leakage from shallow to deep groundwater %s to %s; open wells %s; borewells %s; homes, animals and industry %s; drainage to the stream %s; drying up from ponds and streams %s. '
                 'Shallow groundwater %s and deep groundwater %s' % (n0(f['P']), n0(f['soil_held']), n0(f['Q']), n0(f['recharge']), n0(f['seep_in']), side, n0(f['leak'][0]), n0(f['leak'][1]),
                 n0(f['W1']), n0(f['W2']), n0(f['hai']), n0(f['discharge']), n0(f['ponds_evaporation']), d(f['dS1']), d(f['dS2'])))
    for kk, f in _j.load(open('one_store_flows.json')).items():
        n0 = lambda v: ('%.0f' % v) if v >= 9.5 else ('%.1f' % v)
        A[kk] = (f['name'], 'soil and one body of groundwater in alluvium',
                 'rain %s; held in the soil and used by plants %s; runoff %s; rain sinking to groundwater %s; seepage from stream beds, ponds, tanks and fields %s; wells for irrigation %s; '
                 'homes, animals and industry %s; drainage to the stream %s; sideways flow in %s and out %s; drying up from ponds and streams %s. Groundwater %s' % (
                     n0(f['P']), n0(f['soil_held']), n0(f['Q']), n0(f['recharge']), n0(f['seep_in']), n0(f['W1'] + f['W2']), n0(f['hai']), n0(f['discharge']), n0(f['lat_in']), n0(f['lat_out']),
                     n0(f['ponds_evaporation']), ('gains ' if f['dS1'] >= 0 else 'loses ') + n0(abs(f['dS1']))))
    if k not in A: return h
    v_, g_, t_ = A[k]
    i = h.index('<article class="card" id="u11">'); j = h.index('<div class="vm" id="vm"', i)
    fig = ('<figure class="fig"><img src="fig_block_village_%s.png" alt="A cut-away block of ground under %s village with %s, and a stream cut in cross-section. '
           'A pond on the surface feeds the stream. Arrows show an average year in millimetres: %s." loading="lazy">'
           '<figcaption><b>The village\'s water in one picture.</b> An average year from 2017 to 2024, in millimetres over the village. What comes in is on the left, what leaves is above and on the right. '
           'Most of the rain is held in the soil and goes back to the air through crops, trees and grass. Water held in ponds, tanks and streams from one season to the next is not counted. '
           'The big flows are in bold. The arrows grow with the amount but are not in proportion. The list under the picture gives what the model has worked out for this kind of ground from the wells: how much water the ground holds for each metre of level, when and how fast it drains to streams, how much leaks to the deep rock. These values are shared by all places with the same rock and rain, not fitted for this village alone. The strip on the left is drawn to scale: the top zone, the depth above which groundwater drains to streams, and where the model puts the water level in November and in May over the years.</figcaption></figure>\n') % (k, v_, g_, t_)
    sf = _j.load(open('season_flows.json')).get(k)
    if sf:
        st = sf['store']; r0 = lambda v: '%.0f' % v
        ch = lambda v: ('gains %s' if v >= 0 else 'loses %s') % r0(abs(v))
        if st['mult'] > 1: fig += ('<figure class="fig"><img src="fig_storage_depth_%s.png" alt="A line showing, for %s, the water missing from the shallow ground against the depth of the water level. '
                'In the top %s metres one metre of level stands for %s millimetres of water, below that for %s. A dashed line at %s metres marks the depth above which groundwater drains to streams." loading="lazy">'
                '<figcaption><b>What a metre of water level is worth.</b> The model lets the top %s metres of ground hold %s times as much water per metre as the ground below. '
                'So a fall of one metre near the surface means about %s mm of water gone, and a fall of one metre lower down about %s mm. The bars show where the model puts the level in November and in May over the years. '
                'This is the model\'s rule for this kind of ground, not a measurement at this village.</figcaption></figure>\n') % (
                    k, st['name'], st['top'], r0(st['sy'] * st['mult']), r0(st['sy']), '%.1f' % st['d0'], st['top'], st['mult'], r0(st['sy'] * st['mult']), r0(st['sy']))
        nm = {'K': 'monsoon (June to October)', 'R': 'winter (November to February)', 'Z': 'summer (March to May)'}
        tx = '; '.join('%s: rain %s, rain sinking to groundwater %s, pumped %s, drained to the stream %s, groundwater %s' % (
            nm[q], r0(sf[q]['P']), r0(sf[q]['recharge']), r0(sf[q]['pumped']), r0(sf[q]['drains']), ch(sf[q]['change'])) for q in 'KRZ')
        fig += ('<details class="more"><summary>The same picture season by season</summary><figure class="fig"><img src="fig_block_seasons_%s.png" alt="Three block diagrams of %s, one for each season, in millimetres over the village. %s." loading="lazy">'
                '<figcaption><b>Three seasons, three accounts.</b> In the monsoon the rain fills the soil and the ground. In winter and summer little rain sinks in, wells are pumped and groundwater keeps draining to the stream, so the store usually falls. '
                'In millimetres: %s. Arrow sizes cannot be compared between the three pictures.</figcaption></figure></details>\n') % (k, st['name'], tx, tx)
    si = _j.load(open('surface_info.json')).get(k)
    if si:
        sh = ', '.join('%s %s%%' % (a.lower(), ('%.0f' % b) if b >= 0.5 else 'under 1') for a, b in si['share'].items())
        ent = {0: 'No other micro-watershed drains into this one.', 1: 'A second marker shows where water enters from the micro-watershed above.'}.get(si['entries'], 'Further markers show where water enters from the micro-watersheds above.')
        fig += ('<figure class="fig"><img src="fig_surface_%s.png" alt="A three-dimensional view from the %s of the ground of the micro-watershed that holds %s, '
                '%s by %s kilometres, between %s and %s metres above sea level, coloured by land use in 2023-24: %s. Blue lines show the streams. A marker shows where water leaves." loading="lazy">'
                '<figcaption><b>The ground above.</b> The real surface of the micro-watershed that holds the village, from the elevation and land-use maps of the CoRE Stack (land use of 2023-24). '
                'It is turned so that the point where water leaves faces you. The blue lines are the streams, thicker where more land drains to them. %s Heights are drawn %s times taller than true so that the slopes show.</figcaption></figure>\n'
                % (k, si['seen'], v_, si['km'][0], si['km'][1], si['zmin'], si['zmax'], sh, ent, si['ex']))
    if os.path.exists('fig_network_%s.png' % k):   # 1 Jan 2027: the streams round the example, seen from above
        _i = fig.rfind('<figure class="fig"><img src="fig_surface_')
        if _i >= 0: fig = fig[:_i] + '<div class="pair figs">' + fig[_i:]   # the 3D view and the stream map side by side (user, 1 Jan)
        fig += ('<figure class="fig"><img src="fig_network_%s.png" alt="A map of the streams round the micro-watershed that holds %s. Its outline is red, the streams inside it dark blue, the streams of its neighbours grey. '
                'A green dot marks where a large stream enters from upstream and a blue dot where water leaves." loading="lazy">'
                '<figcaption><b>The same streams from above.</b> The micro-watershed is one link in a chain: water enters from those upstream, picks up its own small streams, and leaves to the one below. '
                'What happens to a stream here is felt downstream, which is why the cards also say what a change does to the stream below.</figcaption></figure>\n') % (k, v_)
        if _i >= 0: fig += '</div>\n'
    return h[:j] + fig + h[j:]
BAS = [(k, n, v, block(k, h)) for k, n, v, h in BAS]
def sharecap(k, h):
    a_ = "stream brings each year to each of the twelve micro-watersheds below."
    n_ = h.count(a_)
    if not n_: print('NO REACH CAPTION', k)
    return h.replace(a_, a_ + " The labels give that loss as a share of all the water the stream brings there in a year.")
BAS = [(k, n, v, sharecap(k, h)) for k, n, v, h in BAS]
# U6 break-even where borewell answers are withheld: from the open-well series of the same queries (works rise and
# sugarcane fall, largest over the replay), read from the staged query tables
def breakeven_open(k, run, h):
    d = '/mnt/user-data/uploads/z/gw-%s/%s/data/processed/' % (k, {'ugo': 'finalcap', 'gom': 'finalcap', 'mau': 'finalcap', 'cau': 'finalcap', 'bhu': 'finalcap', 'tuu': 'finalcap', 'tau': 'finalcap', 'wei': 'finalcap'}.get(k, 'final'))
    nm = {x.lower(): x for x in os.listdir(d)}
    cane = pd.read_csv(d + nm['query_%s_u6_cane.csv' % run]).dtw1.max(); works = -pd.read_csv(d + nm['query_%s_u6_works.csv' % run]).dtw1.min()
    n = 20 * works / cane
    t = ('about %d hectares' % round(n)) if n >= 1.5 else 'about one hectare' if n >= 0.75 else 'about half a hectare' if n >= 0.4 else 'about a third of a hectare'
    print('U6 break-even (open wells)', k, round(works, 3), round(cane, 2), round(n, 2), t)
    m = re.search(r'To weigh supply against demand\..*?</p>', h, flags=re.S)
    return h[:m.end() - 4] + ' Put another way, for open wells these works make up for %s of sugarcane, if the effect of each grows in step with its size.' % t + h[m.end() - 4:]
# per-well-type tag (user, 31 Dec): where borewell answers are withheld the card label speaks for open wells only
def bwtag(h, run):
    """Borewell switch (user, 31 Dec): the pictures show open wells only by default; a button on each card shows the
    borewell series too, with the warning. Files <name>_ow.png are the open-wells-only versions."""
    def f(m):
        return ('<span style="display:flex;flex-direction:column;align-items:flex-end;gap:6px">' + m.group(0) +
                '<button type="button" class="chip" data-bwt aria-pressed="false" style="background:#eceff1;color:#37474f;border:1px solid #b0bec5;cursor:pointer" '
                'title="Tested on borewells the model had never seen, its borewell levels could not be trusted here. The label above is for open wells.">Borewell pictures hidden: show</button></span>')
    h, n = re.subn(r'<span class="chip [a-z]+" data-card="U(?:1|3|4|5|6)">[^<]*</span>', f, h)
    # the words follow the pictures: open wells by default, borewells behind the switch
    h, n1 = re.subn(r'<b>Do not use this picture for the upper (\w+) yet\.</b> It is drawn for borewells, (.*?)</li>',
                    lambda m: '<b>The picture shows open wells</b>, as the model\'s best estimate without a range. The borewell picture is behind the button above. Do not rely on it: for borewells, ' + m.group(2) + '</li>', h, flags=re.S)
    h, n2 = re.subn(r'<b>Do not use the borewell numbers on this card\.</b> (.*?) Read the open-well part only\.',
                    lambda m: '<b>The pictures show open wells only.</b> The button above adds the borewell pictures; do not rely on them. ' + m.group(1), h, flags=re.S)
    h, n3 = re.subn(r'(?:<b>)?Borewells:(?:</b>)? do not use the borewell line for the upper \w+\. ',
                    '<b>Borewells</b> are hidden in the picture; the button above shows them. Do not rely on them. ', h)
    print('borewell texts', n1, n2, n3)
    print('borewell switches', n)
    return h
import os, pandas as pd
# U1 (user, 31 Dec): how well the rise and fall between seasons is predicted, beside the depth. From each main fit's
# <run>_perf_by_region.csv (wells in districts left out in turn), regions weighted by their number of changes:
# (observed swing m, modelled swing m, r of changes, error m, error if no change were assumed m) for open wells, borewells
SWING = {'kru': ((5.3, 4.4, 0.64, 3.11, 4.06), (8.1, 4.6, 0.42, 6.01, 6.59)), 'bhu': ((7.6, 6.8, 0.80, 2.97, 4.87), (10.9, 4.0, 0.43, 7.13, 8.64)),
         'tuu': ((4.6, 4.1, 0.64, 2.90, 3.78), (9.7, 7.2, 0.30, 8.83, 7.46)), 'tau': ((7.5, 5.8, 0.63, 4.00, 5.39), (5.3, 0.3, 0.12, 5.35, 5.34)),
         'cau': ((5.3, 4.7, 0.66, 3.08, 4.14), (8.4, 3.8, 0.24, 7.20, 7.47)), 'mau': ((6.7, 5.0, 0.62, 3.71, 4.69), (14.2, 7.4, 0.46, 8.06, 9.64)), 'wei': ((7.3, 5.4, 0.68, 3.62, 4.92), (9.0, -0.1, -0.13, 7.09, 7.05)), 'gom': ((4.2, 3.2, 0.82, 1.50, 2.53), (0, 0, 0, 0, 0)), 'ugo': ((4.0, 2.7, 0.70, 2.03, 2.76), (0.3, 0.0, 0.11, 1.17, 1.15))}
def swing(k, h):
    (o, p, r, e, z), (o2, p2, r2, e2, z2) = SWING[k]
    how = 'closely' if r >= 0.75 else 'fairly well' if r >= 0.55 else 'loosely'
    t = ('<li><b>Rise and fall are caught better than depth.</b> At open wells in districts the model had not seen, the level moves about %s metres between seasons and the model gives about %s, '
         'following the wells %s. It is off by about %s metres, against %s if one assumed no change at all. ' % (('%g' % round(o, 1)), ('%g' % round(p, 1)), how, ('%g' % round(e, 1)), ('%g' % round(z, 1))))
    if k in ('kru', 'tuu', 'mau'):
        t += ('At borewells the level moves about %g metres and the model gives about %g, off by about %g metres (%g with no change assumed). ' % (round(o2), round(p2), round(e2, 1), round(z2, 1)))
    t += 'The depth itself is less sure than these changes: the model was fitted on changes, and a well stands deeper or shallower than its micro-watershed\'s average.</li>'
    i = h.index('<article class="card" id="u1">'); j = h.index('<section class="care">', i); j = h.index('<ul>', j) + 4
    return h[:j] + t + h[j:]
BAS = [(k, n, v, swing(k, h)) for k, n, v, h in BAS]
def twographs(k, run, h, hide):
    """Two pictures in place of one (user, 31 Dec): open wells, then borewells. Where the borewell answers failed their
    test the borewell picture stays hidden until the button on a card is pressed."""
    n = 0
    for u in ('u1', 'now', 'u3', 'u4', 'u6', 'u4_reach', 'u5_reach', 'u6_reach', 'u4_drought', 'u5_drought', 'u6_drought'):
        ow, bw = 'fig_uc_%s_%s_ow.png' % (u, run), 'fig_uc_%s_%s_bw.png' % (u, run)
        if not (os.path.exists(ow) and os.path.exists(bw)): print('NO TWO FILES', u, run); continue
        def f(m):
            alt = re.sub(r' alt="[^"]*"', '', m.group(1))
            # 1 Jan 2027 (user): open wells and borewells side by side to shorten the tabs (one column on narrow
            # screens, and while the borewell picture is hidden)
            return ('<div class="pair"><img class="zoom" src="%s"%s>' % (ow, m.group(1)) +
                    '<img class="zoom" src="%s" data-bw%s alt="The same picture for borewells."%s></div>' % (bw, ' hidden' if hide else '', alt))
        h, c = re.subn(r'<img src="fig_uc_%s_%s\.png"([^>]*)>' % (re.escape(u), re.escape(run)), f, h); n += c
    print('two pictures', k, n)
    return h
_TWO = {'kru': ('kru_f1_3', False), 'tuu': ('tuu_t10_1', False), 'bhu': ('bhu_b10_3', True), 'tau': ('tau_u4_3', True), 'cau': ('cau_e2_2', True), 'wei': ('wei_a2_2', True), 'ugo': ('ugo_f4_1', True)}
_RUN = {'bhu': 'bhu_b10_3', 'tau': 'tau_u4_3', 'cau': 'cau_e2_2', 'wei': 'wei_a2_2', 'ugo': 'ugo_f4_1'}
def years_text(k, h):
    """31 Dec: the drought and the normal year of each basin's example, as the replays use them after 2017 was barred
    (it lacks June rain in the model's inputs). The sentence was inherited from the Krishna page with Krishna's years."""
    DN = {'kru': (2018, 2021), 'bhu': (2018, 2019), 'tuu': (2018, 2020), 'tau': (2018, 2022), 'cau': (2023, 2024), 'wei': (2018, 2024), 'ugo': (2023, 2024)}
    if k not in DN: return h
    h, n = re.subn(r'A failed monsoon here means one like \d{4}, the driest here of the years on record, and it is compared with a monsoon like \d{4}, the nearest to usual\.',
                   'A failed monsoon here means one like %d, the driest here of 2018 to 2024, and it is compared with a monsoon like %d, the nearest to usual.' % DN[k], h)
    if n != 1: print('MISS years_text', k, n)
    for old in ("driest monsoon on record, 2018, is put in", "then the monsoon of 2018, the driest here, is put in"):
        if DN[k][0] != 2018:
            if h.count(old) != 1: print('MISS years_text dry', k, h.count(old))
            h = h.replace(old, old.replace('2018', str(DN[k][0])))
    return h
BAS = [(k, n, v, years_text(k, h)) for k, n, v, h in BAS]
def gaugemap(k, h):
    """Area tab (user, 31 Dec): the river gauges of the basin and what the model did with each."""
    KR = ('Map of the Krishna basin with its main rivers and 59 river gauges. 18 gauges, drawn as blue circles, taught the model how fast groundwater drains to rivers. '
          '12, orange squares, were left out because their flow pattern shows regulation by dams; 23, yellow triangles, because over 80 per cent of their catchment lies above dams; '
          '6, grey crosses, for too little usable data or a poor match.',
          'How fast groundwater drains to rivers cannot be seen in wells; the model learns it from river gauges. Most gauges sit below dams, where the flow is set by releases and not by the ground, '
          'so only 18 of 59 could be used. ')
    def other(river, n, ok, bad, unv, dams, rest):
        """2 Jan 2027: the gauges that had passed the screens were checked against rain and the long CWC record; the
        map and the text name what that check found (user: label the gauges by what the check identified)."""
        num = lambda c: {1: 'one', 2: 'two', 3: 'three', 4: 'four'}.get(c, str(c))
        parts_alt, parts = [], []
        if ok:
            parts_alt.append('%s passed the checks and %s compared with the model (green diamond%s)' % (num(ok), 'was' if ok == 1 else 'were', '' if ok == 1 else 's'))
            parts.append('%s passed every check and %s compared with the model afterwards, but not used to fit it' % (num(ok), 'was' if ok == 1 else 'were'))
        if bad:
            parts_alt.append('%s had a flow record that was found faulty (pink triangle%s pointing down)' % (num(bad), '' if bad == 1 else 's'))
            parts.append('%s had passed the first screens but %s flow record turned out to be faulty when checked against rain and against the long official record' % (num(bad), 'its' if bad == 1 else 'their'))
        if unv:
            parts_alt.append('%s could not be verified (light blue plus signs)' % num(unv))
            parts.append('%s could not be verified, because there is no long record to check the flow against or the catchment differs from the official one' % num(unv))
        return ('Map of the %s basin with its main rivers and %d river gauges: %s; %d lie below dams (yellow triangles) and %d %s not used (grey cross%s).' % (river, n, '; '.join(parts_alt), dams, rest, 'was' if rest == 1 else 'were', '' if rest == 1 else 'es'),
                'How fast groundwater drains to rivers cannot be seen in wells; the model learnt it from 18 river gauges of the Krishna basin and uses that rule here. '
                'No gauge of the %s basin was used to fit the model. Of its %d gauges, %s. %d lie below dams, where the flow is set by releases and not by the ground. '
                'The daily flows here are worked out from automatic water-level readings and are less reliable than the hand-measured flows of the Krishna.'
                % (river, n, '; '.join(parts), dams))
    T = {'kru': (KR[0], KR[1] + 'No gauge is used directly in fitting the upper Krishna. Until 1 January 2027 two seasonal stations inside it were; their dry-season readings were all zero, '
                 'which most likely means the station was closed, and they made the model drain far too little groundwater to streams above them.'),
         'bhu': (KR[0], KR[1] + 'No gauge was used directly in fitting the upper Bhima.'),
         'tuu': (KR[0], KR[1] + 'Three gauges on the Tungabhadra (ringed) were compared with the model afterwards, but not used to fit it.'),
         'tau': other('Tapi', 7, 0, 3, 0, 3, 1), 'cau': other('Cauvery', 18, 1, 0, 3, 8, 6), 'mau': other('Mahanadi', 22, 0, 1, 0, 13, 8), 'wei': other('Godavari', 30, 0, 1, 0, 18, 11)}
    if k in ('gom', 'ugo'):   # 2 Jan 2027: no gauge map for the Ganga plain, but the same section, in words
        anchor = '</section>\n<section class="stack" id="p-questions">'
        if h.count(anchor) != 1: print('MISS gauge text', k, h.count(anchor)); return h
        txt = ('<div class="panel prose"><h2>The river gauges behind the model</h2><p>How fast groundwater drains to rivers cannot be seen in wells; the model learnt it from 18 river gauges of the Krishna basin and uses that rule here. '
               'No river gauge of this plain was used: daily flows of the Ganga and its tributaries are not published. The one check available is the Gomti at Maighat, whose flow outside the monsoon is known from published studies: '
               'about 60 to 70 millimetres a year over its catchment. The model drains two to three times as much groundwater to the river there, so its drainage on this plain is likely too high.</p></div>\n')
        return h.replace(anchor, txt + anchor)
    if k not in T: return h
    alt, cap = T[k]
    anchor = '</figure></div></div>\n</section>\n<section class="stack" id="p-questions">'
    if h.count(anchor) != 1: print('MISS gaugemap', k, h.count(anchor)); return h
    fig = ('</figure></div></div>\n<div class="panel"><h2>The river gauges behind the model</h2><div class="row wide"><figure class="step"><img class="zoom" src="fig_gauges_%s.png" alt="%s" loading="lazy">'
           '<figcaption><b>Which river gauges taught the model.</b> %s</figcaption></figure></div></div>\n</section>\n<section class="stack" id="p-questions">') % (k, alt, cap)
    return h.replace(anchor, fig)
BAS = [(k, n, v, gaugemap(k, h)) for k, n, v, h in BAS]
def areaparams(k, h):
    """Area tab (user, 2 Jan 2027): the four maps of what the model worked out and where it is most wrong, for every
    basin (scripts/fig_region_params.py; medians from area_figs.json written by the figure cell)."""
    if not os.path.exists('fig_region_params_%s.png' % k): print('MISS areaparams', k); return h
    a = json.load(open('area_figs.json'))[k]['params']
    anchor = '</section>\n<section class="stack" id="p-questions">'
    if h.count(anchor) != 1: print('MISS areaparams anchor', k, h.count(anchor)); return h
    fig = ('<div class="panel"><h2>What the model worked out, and where it is most wrong</h2><figure class="fig mid"><img class="zoom" src="fig_region_params_' + k + '.png" '
           'alt="Four maps of the basin. Three are coloured by what the model worked out for each kind of ground: the depth above which groundwater drains to streams, how much of it drains in a season, and how much water the ground holds per metre. '
           'The fourth shows each observation well coloured by how wrong the model is there when the well\'s district is left out." loading="lazy">'
           '<figcaption><b>One set of values for each kind of ground.</b> The model does not fit each place on its own: all places with the same rock and the same rain share one set of values, learnt from the wells in such ground. '
           'The last map shows each observation well by how far the model is off when that well\'s whole district is kept back: at the middle about '
           + '%.1f metres at %d open wells and %.1f at %d deep wells' % (a['median_open'], a['open_wells'], a['median_deep'], a['deep_wells'])
           + ', and much more at a few.</figcaption></figure></div>\n')
    return h.replace(anchor, fig + anchor)
BAS = [(k, n, v, areaparams(k, h)) for k, n, v, h in BAS]
BAS = [(k, n, v, bwtag(breakeven_open(k, _RUN[k], h), _RUN[k]) if k in _RUN else h) for k, n, v, h in BAS]
ZD = {  # U6.2 (104_zones_pilot.py, run ZONES_all2 of 2 Jan 2027): name, country, shares % (runoff, seasonal, mixed, perennial, aside, other),
        # % of MWS where perennial land is nearer a stream / median m perennial / seasonal / % of MWS where it is flatter
    'kru': ('upper Krishna', 'basalt country', (13.5, 10.8, 9.3, 24.3, 22.8, 19.3), (79, 560, 759, 74)),
    'bhu': ('upper Bhima', 'basalt country', (12.7, 9.9, 7.7, 21.0, 25.0, 23.8), (87, 514, 731, 89)),
    'tuu': ('upper Tungabhadra', 'hard-rock country', (14.0, 8.7, 9.1, 21.3, 17.6, 29.3), (84, 564, 733, 72)),
    'tau': ('upper Tapi', 'basalt country', (19.6, 20.7, 8.0, 16.2, 16.5, 19.1), (75, 478, 655, 87)),
    'cau': ('upper Cauvery', 'hard-rock country', (18.0, 1.0, 2.7, 21.5, 27.1, 29.6), (79, 787, 924, 55)),
    'mau': ('upper Mahanadi', 'hard-rock country', (9.4, 9.9, 8.3, 25.9, 23.2, 23.3), (69, 549, 644, 76)),
    'wei': ('Wainganga', 'hard-rock country', (12.8, 6.2, 5.5, 18.8, 18.8, 37.9), (72, 530, 664, 82)),
    'gom': ('Gomti', None, (1.6, 0.6, 2.1, 55.0, 16.4, 24.3), None),
    'ugo': ('middle Ganga', None, (1.8, 0.5, 1.0, 54.2, 19.2, 23.3), None)}
def zones(k, h):
    """U6.2 (user, 2 Jan 2027): map of monsoon-only and dry-season cropping for every sub-basin; called a cropping map
    until a water-use classification from the NDVI series exists (scripts/104_zones_pilot.py, fig_zones_map.py)"""
    if k not in ZD or not os.path.exists('map_zones_%s.png' % k): return h
    name, country, sh, ter = ZD[k]
    pc = lambda v: ('%.0f' % v) if v >= 1.5 else 'about 1' if v >= 0.75 else 'under 1'
    tens = lambda p: {5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine'}[max(5, min(9, round(p / 10)))]
    alt = ('Map of the %s basin in six colours, with bars of each colour\'s share of the basin: steep and ridge land that sheds rain %s per cent; '
           'land cropped in the monsoon only %s; mixed %s; land cropped in winter or summer in most years %s; cropped land near a canal, tank or large stream %s; '
           'forest, scrub and built-up land %s.' % ((name,) + tuple(pc(v) for v in sh)))
    colours = ('Yellow is land cropped in the monsoon only in most years. Dark green is land that carried a winter or summer crop, or a plantation, in at least five of the nine years. '
               'Light green is in between. Blue is cropped land within reach of a canal, a tank or a large stream: it is set aside, because its water may come from outside. '
               'Brown is steep and ridge land that sheds the rain.')
    if ter:
        found = ('<p>In about %s micro-watersheds out of ten the dark green land lies nearer a stream than the yellow land of the same micro-watershed '
                 '(about %d metres against %d at the middle), and in about %s out of ten it lies on flatter ground. '
                 'That fits what is seen in %s: up the slope the groundwater drains away after the monsoon, and lower down it stays within reach.</p>'
                 % (tens(ter[0]), round(ter[1], -1), round(ter[2], -1), tens(ter[3]), country))
        decide = ('Where to look first. Yellow land up the slope is where rain sinks in and where recharge works are usually built. '
                  'Dark green land lower down is where the water is used, so that is where crops and pumping decide how long it lasts.')
        last = '<li>The model on the other cards does not yet show different water levels under yellow and dark green land. It treats a micro-watershed as one piece.</li>'
    else:
        found = ('<p>On this plain the picture is different from hard-rock country. More than half of the land carries a winter or summer crop in most years, '
                 'and less than one part in a hundred is cropped in the monsoon only. Tube wells and canals reach almost everywhere, so there is no yellow upland to set against a green valley.</p>')
        decide = ('Little, on its own. It shows that dry-season cropping is the rule here, so the questions that matter are how much is pumped and how much the canals bring, not where the land lies.')
        last = '<li>The map does not divide this plain into zones of recharge and of use. That division belongs to hard-rock valleys.</li>'
    card = ('<article class="card" id="u62"> <header><span class="num">6.2</span><h2>Where is land cropped only in the monsoon, and where through the dry season?</h2>'
            '<span class="chip pat">Pilot map of crops, not of groundwater</span></header> '
            '<figure class="fig"><img src="map_zones_%s.png" alt="%s" loading="lazy">'
            '<figcaption>Every 10-metre patch of the %s, from nine years of satellite land-use maps (2017-18 to 2025-26).</figcaption></figure> '
            '<div class="cols"><section><h3>What the picture shows</h3><p>%s</p>%s'
            '<h3>What it can help decide</h3><p>%s</p></section> '
            '<section class="care"><h3>Before you rely on it</h3><ul>'
            '<li><b>It is a map of crops, not of groundwater.</b> A borewell can keep land green anywhere, also high up. The map cannot tell borewell land from land fed by shallow groundwater.</li>'
            '<li>The blue land is picked by distance alone: 1 kilometre from a canal, 200 metres from a tank or pond of a hectare or more, 1 kilometre from a water body of 50 hectares or more, '
            '500 metres from a large stream. These distances are first guesses. Real canal commands reach further, and some blue land is ordinary well-irrigated land.</li>'
            '%s</ul></section></div> </article>') % (k, alt, name, colours, found, decide, last)
    i = h.index('<article class="card" id="u61">'); j = h.index('</article>', i) + len('</article>')
    return h[:j] + '\n' + card + h[j:]
BAS = [(k, n, v, zones(k, h)) for k, n, v, h in BAS]
BAS = [(k, n, v, twographs(k, _TWO[k][0], h, _TWO[k][1]) if k in _TWO else h) for k, n, v, h in BAS]

def layout(k, h):
    """Picture sizes (user, 2 Jan 2027): the storage-against-depth picture, the monsoon-gain picture and the borewell
    headroom map at half width; the U6.1 bar and its map side by side; in a one-store basin the single pictures of the
    cards that elsewhere hold an open-well and a borewell picture at half width too (as an open-well picture is while
    the borewell one is hidden). Every picture made smaller can be enlarged by selecting it."""
    half = lambda m: m.group(0).replace('<figure class="fig">', '<figure class="fig half">', 1).replace('<img src=', '<img class="zoom" src=', 1)
    n = 0
    for pat in (r'<figure class="fig"><img src="fig_storage_depth_', r'<figure class="fig"><img src="fig_uc_u2_', r'<figure class="fig"><img src="map_headroom_', r'<figure class="fig"><img src="fig_uc_u5_[a-z0-9]+_[a-z0-9]+_[a-z0-9]+\.png"'):
        h, c = re.subn(pat, half, h); n += c
    if k not in _TWO:   # one store: single pictures where two-store basins show a pair
        for u in ('u1', 'now', 'u3', 'u4', 'u6', 'u4_reach', 'u5_reach', 'u6_reach', 'u4_drought', 'u5_drought', 'u6_drought'):
            h, c = re.subn(r'<img src="(fig_uc_%s_[a-z0-9]+_[a-z0-9]+_[a-z0-9]+\.png)"' % u, r'<img class="zoom half1" src="\1"', h); n += c
    m = re.search(r'(<figure class="fig"><img src="fig_uc_u61_[^>]*></figure>)(<figure class="fig"><img src="map_retain_.*?</figure>)', h, flags=re.S)
    if m:
        h = h[:m.start()] + '<div class="pair figs">' + m.group(1).replace('<img src=', '<img class="zoom" src=', 1) + m.group(2).replace('<img src=', '<img class="zoom" src=', 1) + '</div>' + h[m.end():]; n += 1
    else: print('MISS layout u61', k)
    print('layout', k, n)
    return h
BAS = [(k, n, v, layout(k, h)) for k, n, v, h in BAS]


for k, n, v, h in BAS:
    assert '</template>' not in h
    out += f'<template id="basin-{k}" data-vill="{v}">{h}</template>\n'
bar = '<div class="basins" role="group" aria-label="River basin"><span>River basin:</span>' + ''.join(f'<button type="button" data-basin="{k}" aria-pressed="false">{n}</button>' for k, n, v, h in BAS) + '</div>'
out += "<script>\nconst BAR=" + json.dumps(bar) + ";\nfunction initPage(){\n" + js1 + "\n" + js2 + "\n}\n" + """
function setBasin(k){const t=document.getElementById('basin-'+k)||document.getElementById('basin-kru');k=t.id.slice(6);
window.__VILL=t.dataset.vill;const m=document.getElementById('main');m.innerHTML=BAR+t.innerHTML;
m.querySelectorAll('[data-basin]').forEach(b=>{b.setAttribute('aria-pressed',b.dataset.basin===k);b.addEventListener('click',()=>{try{sessionStorage.setItem('gwq-basin',b.dataset.basin)}catch(e){}setBasin(b.dataset.basin);scrollTo(0,0)})});
initPage();}
document.addEventListener('click',e=>{const b=e.target.closest('[data-bwt]');if(!b)return;const on=b.getAttribute('aria-pressed')!=='true';
document.querySelectorAll('#main img[data-bw]').forEach(i=>{i.hidden=!on});
document.querySelectorAll('#main [data-bwt]').forEach(x=>{x.setAttribute('aria-pressed',on);x.textContent=on?'Borewell pictures shown, do not rely on them: hide':'Borewell pictures hidden: show'})});
let b0='kru';try{b0=sessionStorage.getItem('gwq-basin')||'kru'}catch(e){}
setBasin(b0);
</script>
</body></html>"""

def smaller(t):
    """Type two points smaller at body size and above, one point smaller below that, never under 12px (user, 29 Dec)."""
    def px(m):
        v = float(m.group(2)); n = v - 2 if v >= 15 else max(12, v - 1) if v > 12 else v
        return m.group(1) + ('%g' % n) + 'px'
    t = re.sub(r'(font-size:)([\d.]+)px', px, t)
    t = re.sub(r'(font:\d00 )([\d.]+)px', px, t)
    t = re.sub(r'clamp\(28px,5vw,42px\)', 'clamp(25px,4.4vw,36px)', t)
    return re.sub(r'clamp\(20px,3vw,26px\)', 'clamp(18px,2.6vw,23px)', t)
# 1 Jan 2027 (user): a more compact page: wider column, paired pictures
# the strip of replayed years opens on demand (it is an explanation of the picture above, three bar charts tall)
out, _ny = re.subn(r'(<figure class="fig"><img src="fig_uc_u3_years_[^"]*"[^>]*>.*?</figure>)',
                   r'<details class="more"><summary>Which years are replayed</summary>\1</details>', out, flags=re.S); print('year strips folded', _ny)
out = out.replace('main{max-width:1040px;', 'main{max-width:1240px;', 1)
out = out.replace('</style>', '.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;align-items:start}'
                  '.pair:has(>img[hidden]){grid-template-columns:minmax(0,1fr)}.pair>img{width:100%;margin:0}.pair:has(>img[hidden])>img:not([hidden]){width:50%;margin:0 auto}'
                  '.fig.half img,.fig img.half1{max-width:50%}.fig.mid img{max-width:70%}.pair.figs{align-items:stretch}.pair.figs>figure{display:flex;flex-direction:column;justify-content:center}'
                  '.pair.figs>figure{margin:0;height:100%;box-sizing:border-box}'
                  '@media (max-width:860px){.pair{grid-template-columns:minmax(0,1fr)}.pair:has(>img[hidden])>img:not([hidden]){width:100%}.fig.half img,.fig img.half1,.fig.mid img{max-width:100%}}</style>', 1)
i = out.index('<script>\nconst BAR=')
out = smaller(out[:i]) + out[i:]
# 31 Dec 2026 (user): the 'Draft for discussion' banner is removed from every basin
out, _nd = re.subn(r'<p class="draft">.*?</p>\s*', '', out, flags=re.S); print('draft banners removed', _nd)
# 31 Dec: 2017 is no longer a candidate drought year (its June rain is missing from the model's inputs)
out = out.replace('had in 2017 to 2024', 'had in 2018 to 2024')
out = out.replace('upper Wainganga', 'Wainganga').replace('Upper Wainganga', 'Wainganga')   # the sub-basin is the whole Wainganga
out = out.replace('"u61":"whatif"}', '"u61":"whatif","u62":"whatif"}')
open('index.html', 'w').write(out); print(len(out))
# NOTE (1 Jan 2027): map_depth_gom_a4_1.png and map_drought_gom_a4_1.png are cropped to their left (open-well) panel
# after copying from the figure set: the model has one store in alluvium and the right-hand panel is empty.
