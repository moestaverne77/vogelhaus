"""Erzeugt models/species_de.json: mitteleuropaeische Arten (Futterhaus, Garten, Wald, Feld) -> englischer Klassenname des BirdTrace-Modells + deutscher Name.
Pro Art eine Liste moeglicher englischer Namen (IOC/Clements schwanken); genommen wird der erste, der im Modell existiert."""
import json, difflib
cls = [c['species_name'] for c in json.load(open('models/birdtrace_classes.json'))]
have = set(cls)
L = [  # (deutsch, [englische Kandidaten])
 ('Kohlmeise',['Great_Tit']),('Blaumeise',['Eurasian_Blue_Tit']),('Tannenmeise',['Coal_Tit']),('Haubenmeise',['Crested_Tit','European_Crested_Tit']),
 ('Sumpfmeise',['Marsh_Tit']),('Weidenmeise',['Willow_Tit']),('Schwanzmeise',['Long-tailed_Tit']),('Kleiber',['Eurasian_Nuthatch']),
 ('Waldbaumläufer',['Eurasian_Treecreeper']),('Gartenbaumläufer',['Short-toed_Treecreeper']),('Haussperling',['House_Sparrow']),
 ('Feldsperling',['Eurasian_Tree_Sparrow']),('Heckenbraunelle',['Dunnock']),('Rotkehlchen',['European_Robin']),
 ('Amsel',['Common_Blackbird','Eurasian_Blackbird']),('Singdrossel',['Song_Thrush']),('Misteldrossel',['Mistle_Thrush']),
 ('Wacholderdrossel',['Fieldfare']),('Rotdrossel',['Redwing']),('Zaunkönig',['Eurasian_Wren']),('Buchfink',['Common_Chaffinch']),
 ('Bergfink',['Brambling']),('Grünfink',['European_Greenfinch']),('Stieglitz',['European_Goldfinch']),('Erlenzeisig',['Eurasian_Siskin']),
 ('Girlitz',['European_Serin']),('Bluthänfling',['Eurasian_Linnet','Common_Linnet']),('Birkenzeisig',['Common_Redpoll','Redpoll']),
 ('Gimpel',['Eurasian_Bullfinch']),('Kernbeißer',['Hawfinch']),('Fichtenkreuzschnabel',['Red_Crossbill']),('Goldammer',['Yellowhammer']),
 ('Rohrammer',['Common_Reed_Bunting','Reed_Bunting']),('Buntspecht',['Great_Spotted_Woodpecker']),('Kleinspecht',['Lesser_Spotted_Woodpecker']),
 ('Grünspecht',['European_Green_Woodpecker','Eurasian_Green_Woodpecker']),('Grauspecht',['Grey-headed_Woodpecker','Gray-headed_Woodpecker']),('Schwarzspecht',['Black_Woodpecker']),
 ('Mittelspecht',['Middle_Spotted_Woodpecker']),('Eichelhäher',['Eurasian_Jay']),('Elster',['Eurasian_Magpie']),('Rabenkrähe',['Carrion_Crow']),
 ('Nebelkrähe',['Hooded_Crow']),('Dohle',['Western_Jackdaw','Eurasian_Jackdaw']),('Saatkrähe',['Rook']),('Kolkrabe',['Common_Raven']),
 ('Star',['Common_Starling','European_Starling']),('Ringeltaube',['Common_Wood_Pigeon','Common_Wood-Pigeon']),('Türkentaube',['Eurasian_Collared_Dove','Eurasian_Collared-Dove']),
 ('Straßentaube',['Rock_Dove','Feral_Pigeon','Rock_Pigeon']),('Hohltaube',['Stock_Dove']),('Mönchsgrasmücke',['Eurasian_Blackcap']),
 ('Gartengrasmücke',['Garden_Warbler']),('Zilpzalp',['Common_Chiffchaff']),('Fitis',['Willow_Warbler']),('Wintergoldhähnchen',['Goldcrest']),
 ('Sommergoldhähnchen',['Common_Firecrest']),('Hausrotschwanz',['Black_Redstart']),('Gartenrotschwanz',['Common_Redstart']),
 ('Bachstelze',['White_Wagtail']),('Gebirgsstelze',['Grey_Wagtail','Gray_Wagtail']),('Baumpieper',['Tree_Pipit']),('Wiesenpieper',['Meadow_Pipit']),
 ('Feldlerche',['Eurasian_Skylark']),('Trauerschnäpper',['European_Pied_Flycatcher']),('Grauschnäpper',['Spotted_Flycatcher']),
 ('Mauersegler',['Common_Swift']),('Rauchschwalbe',['Barn_Swallow']),('Mehlschwalbe',['Common_House_Martin','Western_House-Martin']),('Wendehals',['Eurasian_Wryneck']),
 ('Pirol',['Eurasian_Golden_Oriole']),('Neuntöter',['Red-backed_Shrike']),('Eisvogel',['Common_Kingfisher']),('Sperber',['Eurasian_Sparrowhawk']),
 ('Habicht',['Northern_Goshawk','Eurasian_Goshawk']),('Mäusebussard',['Common_Buzzard']),('Turmfalke',['Common_Kestrel','Eurasian_Kestrel']),('Waldkauz',['Tawny_Owl']),
 ('Schleiereule',['Western_Barn_Owl','Barn_Owl']),('Waldohreule',['Long-eared_Owl']),('Rebhuhn',['Grey_Partridge','Gray_Partridge']),('Fasan',['Common_Pheasant','Ring-necked_Pheasant']),
 ('Stockente',['Mallard']),('Halsbandsittich',['Rose-ringed_Parakeet']),('Wacholderdrossel',['Fieldfare']),('Klappergrasmücke',['Lesser_Whitethroat']),
 ('Dorngrasmücke',['Greater_Whitethroat','Common_Whitethroat']),('Nachtigall',['Common_Nightingale']),('Blaukehlchen',['Bluethroat']),
 ('Schwarzkehlchen',['European_Stonechat','Common_Stonechat']),('Braunkehlchen',['Whinchat']),('Steinschmätzer',['Northern_Wheatear']),
 ('Berghänfling',['Twite']),('Bartmeise',['Bearded_Reedling','Bearded_Parrotbill']),('Wasseramsel',['White-throated_Dipper']),
]
out, missing = {}, []
for de, cands in L:
    hit = next((c for c in cands if c in have), None)
    if hit: out[hit] = de
    else: missing.append((de, cands, difflib.get_close_matches(cands[0], cls, n=3, cutoff=0.6)))
json.dump(out, open('models/species_de.json', 'w'), ensure_ascii=False, indent=0)
print(len(out), 'Arten in der Liste |', len(missing), 'nicht gefunden:')
for m in missing: print('  ', m)
