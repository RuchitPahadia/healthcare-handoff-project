"""Fixed lists of names for marking typed answers. Names only, no patient data.

These are our own lists, written from general knowledge. They are not an official
list, they are not complete, and nobody has checked them as a clinical reference.

A group is written as one line, its names split by "|". All names of a group mean
the same thing. A combination is never in a group with one of its ingredients, and
a drug class is never in a group with a drug.
"""


def _groups(text: str) -> tuple:
    return tuple(tuple(n.strip() for n in line.split("|"))
                 for line in text.strip().splitlines())


def _names(text: str) -> tuple:
    return tuple(n.strip() for line in text.strip().splitlines()
                 for n in line.split(",") if n.strip())


# medicines: British and international names, common brands in the UK, India and the US
OTHER_NAMES = _groups("""
paracetamol | acetaminophen | tylenol | panadol | calpol | dolo | crocin
ibuprofen | brufen | advil | nurofen | motrin
aspirin | acetylsalicylic acid | ecosprin | disprin
naproxen | naprosyn
diclofenac | voltarol | voltaren | voveran
co-codamol | codeine with paracetamol
amoxicillin | amoxycillin | amoxil | mox
co-amoxiclav | augmentin | clavam | amoxicillin clavulanate | amoxicillin and clavulanic acid | amoxicillin clavulanic acid
piperacillin-tazobactam | tazocin | zosyn | pip-taz | piptaz
ceftriaxone | rocephin | monocef
cefalexin | cephalexin | keflex
meropenem | meronem | merrem
vancomycin | vancocin | vancomycin hydrochloride
gentamicin | gentamycin | genticin | gentamicin sulfate
metronidazole | flagyl
azithromycin | zithromax | azithral
clarithromycin | klaricid | klacid | biaxin
erythromycin | erythrocin
doxycycline | vibramycin
nitrofurantoin | macrobid | macrodantin
flucloxacillin | floxapen
phenoxymethylpenicillin | penicillin v
benzylpenicillin | penicillin g
co-trimoxazole | septrin | bactrim | trimethoprim sulfamethoxazole
ciprofloxacin | ciproxin | cipro | ciplox | ciprofloxacin hydrochloride
levofloxacin | levaquin | tavanic
linezolid | zyvox
fluconazole | diflucan
aciclovir | acyclovir | zovirax
oseltamivir | tamiflu
furosemide | frusemide | lasix
bumetanide | burinex
spironolactone | aldactone
bendroflumethiazide | bendrofluazide
amlodipine | norvasc | istin | amlong | amlodipine besilate | amlodipine besylate
lisinopril | zestril | prinivil
ramipril | tritace | altace | cardace
losartan | cozaar | losar
bisoprolol | concor | cardicor | bisoprolol fumarate
labetalol | trandate | labetalol hydrochloride
metoprolol | lopressor | betaloc
digoxin | lanoxin
amiodarone | cordarone
glyceryl trinitrate | gtn | nitroglycerin
atorvastatin | lipitor | atorva | atorvastatin calcium
simvastatin | zocor
warfarin | coumadin | marevan | warfarin sodium
apixaban | eliquis
rivaroxaban | xarelto
dabigatran | pradaxa
enoxaparin | clexane | lovenox | enoxaparin sodium
dalteparin | fragmin
fondaparinux | arixtra
clopidogrel | plavix | clopilet
ticagrelor | brilique | brilinta
omeprazole | losec | prilosec | omez
pantoprazole | protonix | pantocid | pan
lansoprazole | zoton | prevacid
ondansetron | zofran | emeset | ondansetron hydrochloride
metoclopramide | maxolon | reglan | primperan | perinorm
prochlorperazine | stemetil
cyclizine | valoid
domperidone | motilium
lactulose | duphalac
senna | sennosides | senokot
salbutamol | albuterol | ventolin | asthalin | proair | salbutamol sulfate
tiotropium | spiriva
ipratropium | atrovent
prednisolone | omnacortil
hydrocortisone | solu-cortef
dexamethasone | decadron
metformin | glucophage | glycomet | metformin hydrochloride
gliclazide | diamicron
soluble insulin | insulin soluble | regular insulin | actrapid | insulin actrapid
insulin glargine | glargine | lantus
insulin aspart | novorapid | novolog
insulin lispro | humalog
levothyroxine | thyroxine | eltroxin | thyronorm | levothyroxine sodium
morphine | morphine sulfate | morphine sulphate
oxycodone | oxynorm | oxycontin | oxycodone hydrochloride
tramadol | ultram | tramadol hydrochloride
fentanyl | durogesic
naloxone | narcan
haloperidol | haldol | serenace
lorazepam | ativan
diazepam | valium
midazolam | hypnovel
chlordiazepoxide | librium
sertraline | zoloft | lustral | sertraline hydrochloride
fluoxetine | prozac
levetiracetam | keppra | levipil
phenytoin | dilantin | epanutin | eptoin | phenytoin sodium
carbamazepine | tegretol
sodium valproate | epilim
co-careldopa | sinemet | carbidopa levodopa | levodopa carbidopa
allopurinol | zyloric | zyloprim
tacrolimus | prograf
filgrastim | neupogen
acetylcysteine | n-acetylcysteine | parvolex
phytomenadione | phytonadione | vitamin k | vitamin k1
thiamine | vitamin b1
folic acid | folate
sodium chloride | normal saline | saline
compound sodium lactate | hartmann's | hartmanns
chlorphenamine | chlorpheniramine | piriton
epinephrine | adrenaline
norepinephrine | noradrenaline
lidocaine | lignocaine
rifampicin | rifampin
pethidine | meperidine
glibenclamide | glyburide
ciclosporin | cyclosporine | cyclosporin
colecalciferol | cholecalciferol
torasemide | torsemide
beclometasone | beclomethasone
chlortalidone | chlorthalidone
indometacin | indomethacin
estradiol | oestradiol
hyoscine butylbromide | buscopan
lithium | lithium carbonate | priadel
heparin | heparin sodium
codeine | codeine phosphate
amitriptyline | amitriptyline hydrochloride
diltiazem | diltiazem hydrochloride
verapamil | verapamil hydrochloride
vitamin b12 | b12
""")

ALLERGEN_OTHER_NAMES = _groups("""
sulfa | sulpha | sulfonamide | sulphonamide
soya | soy
peanut | groundnut
kiwi | kiwi fruit
bee sting | bee venom
wasp sting | wasp venom
house dust mite | dust mite
chlorhexidine | hibiscrub
iodinated contrast | iodine contrast
cow's milk | cows milk | cow milk
egg | hen's egg
adhesive tape | sticking tape
""")

TEST_OTHER_NAMES = _groups("""
full blood count | fbc | cbc | complete blood count
urea and electrolytes | u&e | u and e | u&es | ue | ues | urea electrolytes
creatinine and electrolytes
liver function | lft | lfts | liver function tests
thyroid function | tft | tfts
c-reactive protein | crp | c reactive protein
chest x-ray | cxr | chest xray | chest radiograph
electrocardiogram | ecg | ekg
echocardiogram | echo
transthoracic echocardiogram | transthoracic echo | tte
ct head | ct brain | head ct
arterial blood gas | abg
venous blood gas | vbg
haemoglobin | hemoglobin | hb
hba1c | hb a1c | a1c | glycated haemoglobin
troponin | trop
magnesium | mg
phosphate | po4
potassium | k | k+
sodium | na
blood glucose | glucose
coagulation | coag | clotting
pt aptt | pt/aptt
group and save | g&s | group save
urine culture | urine c&s
blood culture | blood cultures
lipid | lipids
platelet | platelets | plt
brain natriuretic peptide | bnp
creatine kinase | ck
pregnancy | hcg | bhcg
ferritin
d-dimer | ddimer
""")

# classes, never the same as a drug in them, and no other name when written in brackets
DRUG_CLASSES = _names("""
penicillin, penicillins, cephalosporin, cephalosporins, nsaid, nsaids, opioid, opioids,
opiate, opiates, sulfa, sulpha, sulfonamide, sulphonamide, macrolide, macrolides,
tetracycline, tetracyclines, betalactam, beta lactam, statin, statins, beta blocker,
ace inhibitor, anticoagulant, antiplatelet, antibiotic, antibiotics, diuretic, steroid,
benzodiazepine, insulin, contrast, adhesive, aminoglycoside, quinolone, fluoroquinolone,
glycopeptide, carbapenem, ppi, laxative, antiemetic, analgesic
""")

# words that do not say which test it is
TEST_FILLER_WORDS = frozenset("""
repeat repeated chase final result report check recheck level test sample confirm follow
up review send sent take obtain await awaiting pending urgent next second serum plasma
before after post operative op theatre dose at for of the a an to or on in if not
applicable screen profile panel sensitivities sensitivity monitoring today tomorrow
morning evening tonight overnight am pm daily hourly hour four two new please arrange
request do get rpt
""".split())

# words beside an allergen that do not matter
ALLERGY_FILLER_WORDS = frozenset("allergy allergies drug drugs product products".split())

# forms a medicine comes in
FORMS = frozenset("""
tablet tablets tab tabs capsule capsules cap caps injection injections inj infusion
infusions solution inhaler inhalers nebuliser nebulisers nebulizer nebulizers neb nebs
cream ointment patch patches drop drops syrup suspension liquid elixir suppository
suppositories spray gel lotion powder ampoule ampoules vial vials pen pens
modified prolonged release dispersible effervescent mr sr xl xr cr ec
""".split())

# ways to give a medicine; beside its name they say nothing about which one it is
ROUTE_WORDS = frozenset("""
iv im sc po pr sl oral orally intravenous intravenously intramuscular subcutaneous subcut
subcutaneously rectal sublingual inhaled nebulised nebulized topical
""".split())

# "(with food)" and "(with caution)" beside a medicine are remarks. Any other "(with ...)" that
# is no medicine we know is not certain, so its name is not asked by typing
REMARK_WORDS = FORMS | ROUTE_WORDS | frozenset("""
food meal meals milk water breakfast lunch dinner supper snack juice plenty full glass
caution care of or a the before after each every
""".split())

# further words that name nothing in a bracket without "with": "(rash as a child)"
NOTE_WORDS = frozenset("""
allergy allergic reaction severe mild moderate home own regular usual supply as child
childhood sliding scale
""".split())

# a brand with more in it than the name before the bracket. "Amoxicillin (Augmentin)" may mean
# either, but this pair is in our own lists (check_pools.DRUGS), where it means the infusion
BRAND_BESIDE = (("thiamine", "pabrinex"),)

# another strength of a salt solution, said in words
PART_WORDS = frozenset("""
half quarter third thirds fifth fifths tenth tenths double twice strength hypertonic hypotonic
diluted dilute concentrated strong weak seminormal
""".split())

# the same way, said in other words: "PO" is "oral", and "IV" is neither
SAME_ROUTE = {
    "po": "oral", "orally": "oral", "intravenous": "iv", "intravenously": "iv",
    "intramuscular": "im", "subcutaneous": "sc", "subcut": "sc", "subcutaneously": "sc",
    "rectal": "pr", "sublingual": "sl", "nebulised": "inhaled", "nebulized": "inhaled"}

# units that say the same
UNIT_NAMES = {"unit": "units", "iu": "units"}
# what a strength is per: how the word begins, what it is counted in, and how many of those
PER_UNITS = (("mic", "mcg", 1), ("ml", "ml", 1), ("l", "ml", 1000), ("min", "minute", 1),
             ("h", "hour", 1), ("da", "hour", 24), ("do", "dose", 1), ("pu", "dose", 1),
             ("sp", "dose", 1), ("ac", "dose", 1))

# names of which the letter A is a part: "Hepatitis A" is not "Hepatitis"
NAMED_BY_LETTER = ("vitamin", "vit", "hepatitis", "hep", "influenza", "flu", "group", "type",
                   "strep", "streptococcus", "immunoglobulin", "inhibin", "papp", "haemophilia",
                   "hemophilia")

# words of a test's name that may be left out, but not swapped for each other
OPPOSITES = (("before", "after"), ("pre", "post"), ("morning", "evening"), ("am", "pm"),
             ("today", "tomorrow"))

# written beside a generic name in brackets; not the same as any one medicine
BRANDS_ONLY = ("Pabrinex",)

# one letter apart and not the same; known only so that neither counts as a slip of the other
LOOK_ALIKES = ("ureteroscopy", "urethroscopy", "urethrogram", "ureterogram", "myelogram",
               "pyelogram", "ileum", "ilium", "peroneal", "perineal", "lactate", "lactase",
               "mustard", "custard", "sulfite", "sulfide", "coumarin", "lodine", "lustra",
               "sodium nitrite", "sodium nitrate", "sodium chlorite")

# generic names in hospital use, and allergens a medicine might be mistaken for
KNOWN_MEDICINES = _names("""
iodide, iodine, caffeine, clavulanate, potassium clavulanate, sulbactam, tazobactam sodium,
abacavir, abatacept, abiraterone, acamprosate, acarbose, acebutolol, aceclofenac,
acenocoumarol, acetazolamide, acetylcysteine, aciclovir, acitretin, adalimumab, adapalene,
adefovir, adenosine, adrenaline, albendazole, alendronic acid, alfacalcidol, alfentanil,
alfuzosin, aliskiren, allopurinol, alogliptin, alprazolam, alteplase, amantadine,
ambrisentan, amikacin, amiloride, aminophylline, amiodarone, amisulpride, amitriptyline,
amlodipine, amoxicillin, amphotericin, ampicillin, anastrozole, apixaban, apomorphine,
aprepitant, argatroban, aripiprazole, artesunate, asenapine, aspirin, atazanavir,
atenolol, atomoxetine, atorvastatin, atosiban, atovaquone, atracurium, atropine,
azacitidine, azathioprine, azithromycin, aztreonam, baclofen, baricitinib, basiliximab,
beclometasone, bedaquiline, benazepril, bendamustine, bendroflumethiazide, benserazide,
benzathine penicillin, benzylpenicillin, betahistine, betamethasone, bevacizumab,
bezafibrate, bicalutamide, bimatoprost, bisacodyl, bisoprolol, bivalirudin, bleomycin,
bortezomib, bosentan, brimonidine, brinzolamide, brivaracetam, bromocriptine, budesonide,
bumetanide, bupivacaine, buprenorphine, bupropion, buspirone, busulfan, cabergoline,
caffeine citrate, calcipotriol, calcitonin, calcitriol, calcium carbonate,
calcium chloride, calcium gluconate, canagliflozin, candesartan, capecitabine,
capreomycin, captopril, carbamazepine, carbidopa, carbimazole, carbocisteine,
carboplatin, carfilzomib, carvedilol, caspofungin, cefaclor, cefadroxil, cefalexin,
cefazolin, cefepime, cefixime, cefoperazone, cefotaxime, cefoxitin, cefpodoxime,
ceftaroline, ceftazidime, ceftriaxone, cefuroxime, celecoxib, cetirizine, cetuximab,
chloral hydrate, chlorambucil, chloramphenicol, chlordiazepoxide, chlorhexidine,
chloroquine, chlorphenamine, chlorpromazine, chlorpropamide, chlortalidone, ciclosporin,
cilastatin, cilazapril, cilostazol, cimetidine, cinacalcet, cinnarizine, ciprofibrate,
ciprofloxacin, cisatracurium, cisplatin, citalopram, cladribine, clarithromycin,
clavulanic acid, clindamycin, clobazam, clobetasol, clofazimine, clomethiazole,
clomifene, clomipramine, clonazepam, clonidine, clopidogrel, clotrimazole, clozapine,
co-amoxiclav, co-beneldopa, co-careldopa, co-codamol, co-dydramol, co-trimoxazole,
codeine, colchicine, colecalciferol, colestyramine, colistimethate, colistin,
compound sodium lactate, cyanocobalamin, cyclizine, cyclopentolate, cyclophosphamide,
cycloserine, cytarabine, dabigatran, dacarbazine, dalbavancin, dalteparin, danaparoid,
dantrolene, dapagliflozin, dapsone, daptomycin, darbepoetin, darifenacin, darunavir,
dasatinib, daunorubicin, deferasirox, deferiprone, degarelix, delamanid, denosumab,
desferrioxamine, desflurane, desipramine, desloratadine, desmopressin, desogestrel,
dexamethasone, dexamfetamine, dexmedetomidine, dextrose, diamorphine, diazepam,
diazoxide, diclofenac, dicycloverine, digoxin, dihydrocodeine, diltiazem,
dimenhydrinate, dinoprostone, diphenhydramine, dipyridamole, disopyramide, disulfiram,
dobutamine, docetaxel, docusate, dofetilide, dolutegravir, domperidone, donepezil,
dopamine, dopexamine, doripenem, dorzolamide, dosulepin, doxapram, doxazosin, doxepin,
doxorubicin, doxycycline, dronedarone, droperidol, dulaglutide, duloxetine, dutasteride,
edoxaban, efavirenz, eltrombopag, empagliflozin, emtricitabine, enalapril, enoxaparin,
entacapone, entecavir, enzalutamide, ephedrine, epinephrine, epirubicin, eplerenone,
epoetin alfa, epoprostenol, eprosartan, eptifibatide, ertapenem, erythromycin,
escitalopram, eslicarbazepine, esmolol, esomeprazole, estradiol, etanercept,
ethambutol, ethosuximide, etomidate, etoposide, etoricoxib, everolimus, exemestane,
exenatide, ezetimibe, famciclovir, famotidine, febuxostat, felodipine, fenofibrate,
fentanyl, ferrous fumarate, ferrous gluconate, ferrous sulfate, fesoterodine,
fexofenadine, fidaxomicin, filgrastim, finasteride, fingolimod, flecainide,
flucloxacillin, fluconazole, flucytosine, fludarabine, fludrocortisone, flumazenil,
flunarizine, fluorouracil, fluoxetine, flupentixol, fluphenazine, flurazepam,
flutamide, fluticasone, fluvastatin, fluvoxamine, folic acid, folinic acid,
fomepizole, fondaparinux, formoterol, fosaprepitant, foscarnet, fosfomycin,
fosinopril, fosphenytoin, fulvestrant, furosemide, fusidic acid, gabapentin,
galantamine, ganciclovir, gefitinib, gemcitabine, gemfibrozil, gentamicin,
glibenclamide, gliclazide, glimepiride, glipizide, glucagon, glucose,
glyceryl trinitrate, glycopyrronium, goserelin, granisetron, griseofulvin,
guaifenesin, guanethidine, haloperidol, heparin, hydralazine, hydrochlorothiazide,
hydrocortisone, hydromorphone, hydroxocobalamin, hydroxycarbamide,
hydroxychloroquine, hydroxyzine, hyoscine butylbromide, hyoscine hydrobromide,
ibandronic acid, ibuprofen, icatibant, idarubicin, idarucizumab, ifosfamide, iloprost,
imatinib, imipenem, imipramine, indacaterol, indapamide, indometacin, infliximab,
insulin aspart, insulin degludec, insulin detemir, insulin glargine, insulin glulisine,
insulin lispro, ipratropium, irbesartan, irinotecan, isoflurane, isoniazid,
isoprenaline, isosorbide dinitrate, isosorbide mononitrate, isotretinoin,
ispaghula husk, itraconazole, ivabradine, ivermectin, ketamine, ketoconazole,
ketoprofen, ketorolac, labetalol, lacosamide, lactulose, lamivudine, lamotrigine,
lanreotide, lansoprazole, lapatinib, latanoprost, leflunomide, lenalidomide,
lercanidipine, letrozole, leuprorelin, levetiracetam, levobupivacaine,
levocetirizine, levodopa, levofloxacin, levomepromazine, levonorgestrel,
levosimendan, levothyroxine, lidocaine, linagliptin, linezolid, liothyronine,
liraglutide, lisdexamfetamine, lisinopril, lithium carbonate, lithium citrate,
lofepramine, lomustine, loperamide, lopinavir, loratadine, lorazepam, losartan,
lurasidone, lymecycline, macrogol, magnesium sulfate, mannitol, mebendazole,
mebeverine, medroxyprogesterone, mefenamic acid, mefloquine, megestrol, meloxicam,
melphalan, memantine, mepivacaine, mercaptopurine, meropenem, mesalazine, mesna,
metaraminol, metformin, methadone, methenamine, methimazole, methocarbamol,
methotrexate, methyldopa, methylene blue, methylphenidate, methylprednisolone,
metoclopramide, metolazone, metoprolol, metronidazole, metyrapone, mexiletine,
mianserin, micafungin, miconazole, midazolam, midodrine, mifepristone, milrinone,
minocycline, minoxidil, mirabegron, mirtazapine, misoprostol, mitomycin,
mitoxantrone, mivacurium, moclobemide, modafinil, mometasone, montelukast, morphine,
moxifloxacin, moxonidine, mupirocin, mycophenolate, nabumetone, nadolol, nadroparin,
nafcillin, naftidrofuryl, nalbuphine, naloxegol, naloxone, naltrexone, naproxen,
naratriptan, natalizumab, nateglinide, nebivolol, nefopam, nelfinavir, neomycin,
neostigmine, nevirapine, nicardipine, nicorandil, nicotine, nifedipine, nilotinib,
nimodipine, nitrazepam, nitrofurantoin, nitroprusside, nizatidine, noradrenaline,
norepinephrine, norethisterone, norfloxacin, nortriptyline, nystatin, obinutuzumab,
octreotide, ofloxacin, olanzapine, olaparib, olmesartan, olopatadine, omalizumab,
omeprazole, ondansetron, orlistat, orphenadrine, oseltamivir, oxaliplatin, oxazepam,
oxcarbazepine, oxybutynin, oxycodone, oxytetracycline, oxytocin, paclitaxel,
paliperidone, palonosetron, pamidronate, pancreatin, pancuronium, pantoprazole,
paracetamol, parecoxib, paroxetine, pazopanib, pegfilgrastim, pembrolizumab,
pemetrexed, penicillamine, pentamidine, pentazocine, pentobarbital, pentoxifylline,
perampanel, pergolide, perindopril, permethrin, pethidine, phenelzine, phenindione,
phenobarbital, phenoxybenzamine, phenoxymethylpenicillin, phentolamine,
phenylephrine, phenytoin, phytomenadione, pilocarpine, pimozide, pindolol,
pioglitazone, piperacillin, piperacillin-tazobactam, piracetam, pirfenidone,
piroxicam, pizotifen, plerixafor, posaconazole, potassium chloride,
potassium citrate, pramipexole, prasugrel, pravastatin, praziquantel, prazosin,
prednisolone, prednisone, pregabalin, prilocaine, primaquine, primidone,
probenecid, procainamide, procarbazine, prochlorperazine, procyclidine,
progesterone, promazine, promethazine, propafenone, propantheline, propofol,
propranolol, propylthiouracil, protamine, protriptyline, prucalopride,
pseudoephedrine, pyrazinamide, pyridostigmine, pyridoxine, pyrimethamine,
quetiapine, quinapril, quinidine, quinine, rabeprazole, raloxifene, raltegravir,
ramipril, ranitidine, ranolazine, rasagiline, rasburicase, reboxetine,
remifentanil, repaglinide, ribavirin, riboflavin, rifabutin, rifampicin,
rifapentine, rifaximin, riluzole, risedronate, risperidone, ritonavir, rituximab,
rivaroxaban, rivastigmine, rizatriptan, rocuronium, roflumilast, romiplostim,
ropinirole, ropivacaine, rosuvastatin, rotigotine, rufinamide, sacubitril,
salbutamol, salmeterol, saxagliptin, selegiline, semaglutide, senna, sertraline,
sevelamer, sevoflurane, sildenafil, simvastatin, sirolimus, sitagliptin,
sodium bicarbonate, sodium chloride, sodium picosulfate, sodium valproate,
sofosbuvir, solifenacin, soluble insulin, somatostatin, sorafenib, sotalol,
spironolactone, streptokinase, streptomycin, sucralfate, sugammadex,
sulfadiazine, sulfadoxine, sulfamethoxazole, sulfasalazine, sulindac, sulpiride,
sumatriptan, sunitinib, suxamethonium, tacrolimus, tadalafil, tamoxifen,
tamsulosin, tapentadol, tazobactam, teicoplanin, telmisartan, temazepam,
temocillin, temozolomide, tenecteplase, tenofovir, tenoxicam, terazosin,
terbinafine, terbutaline, teriparatide, terlipressin, testosterone,
tetrabenazine, tetracaine, tetracycline, thalidomide, theophylline, thiamine,
thiopental, ticagrelor, ticarcillin, ticlopidine, tigecycline, timolol,
tinidazole, tinzaparin, tiotropium, tirofiban, tizanidine, tobramycin,
tocilizumab, tofacitinib, tolazamide, tolbutamide, tolterodine, tolvaptan,
topiramate, topotecan, torasemide, tramadol, trandolapril, tranexamic acid,
tranylcypromine, trastuzumab, travoprost, trazodone, treprostinil, tretinoin,
triamcinolone, triamterene, triazolam, trifluoperazine, trihexyphenidyl,
trimethoprim, trimipramine, tropicamide, trospium, umeclidinium, urokinase,
ursodeoxycholic acid, ustekinumab, valaciclovir, valganciclovir, valproic acid,
valsartan, vancomycin, vardenafil, varenicline, vasopressin, vecuronium,
vedolizumab, venlafaxine, verapamil, vigabatrin, vildagliptin, vilanterol,
vinblastine, vincristine, vindesine, vinorelbine, vitamin a, vitamin b,
vitamin b1, vitamin b6, vitamin b12, vitamin c, vitamin d, vitamin e, vitamin k,
voriconazole, warfarin, xylometazoline, zafirlukast, zanamivir, zidovudine,
zinc sulfate, ziprasidone, zoledronic acid, zolmitriptan, zolpidem, zonisamide,
zopiclone, zuclopenthixol
""")
