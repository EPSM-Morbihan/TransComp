"""Test de bout en bout de la couche métier, sur une base temporaire."""
import datetime as dt
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.stdout.reconfigure(encoding="utf-8")

TEMP = Path(tempfile.mkdtemp(prefix="transports_test_"))
POSTE = TEMP / "poste"
TRAVAIL = TEMP / "travail"
POSTE.mkdir()
TRAVAIL.mkdir()

# Isolation : ces deux variables tiennent les tests à l'écart du vrai
# %LOCALAPPDATA% de l'utilisateur et de son dossier de travail.
os.environ["TRANSCOMP_POSTE"] = str(POSTE)
os.environ["TRANSCOMP_DONNEES"] = str(TRAVAIL)

from app import atih, bdd, config, sejours, services  # noqa: E402
from outils.exemple_export import ecrire as ecrire_export  # noqa: E402

# L'export des séjours vit désormais dans le dossier de travail. Il est
# fabriqué ici plutôt que recopié : ses dates sont calculées par rapport au
# jour où les tests tournent, ce qui les met à l'abri du calendrier.
EXPORT = TRAVAIL / "export_sejours.csv"
ecrire_export(EXPORT)

ok = fail = 0


def verifier(libelle, condition, detail=""):
    global ok, fail
    if condition:
        ok += 1
        print(f"  [OK]    {libelle}")
    else:
        fail += 1
        print(f"  [ECHEC] {libelle} {detail}")


def refus_attendu(libelle, fonction):
    try:
        fonction()
    except (services.ErreurSaisie, services.ErreurAuthentification) as exc:
        verifier(f"{libelle} -> refuse : {exc}", True)
    except Exception as exc:  # noqa: BLE001
        verifier(libelle, False, f"exception inattendue : {exc!r}")
    else:
        verifier(libelle, False, "ACCEPTE alors qu'il fallait refuser")


print("=== 1. Demarrage et premier lancement ===")
bdd.initialiser()
verifier("premier lancement detecte", bdd.premier_lancement())
refus_attendu("mot de passe trop faible", lambda: services.creer_administrateur_initial("admin", "court"))
refus_attendu("mot de passe sans majuscule", lambda: services.creer_administrateur_initial("admin", "transport*26"))
refus_attendu("mot de passe sans caractere special", lambda: services.creer_administrateur_initial("admin", "Transport2026"))
compte = services.creer_administrateur_initial("Admin", "Transport*2026")
verifier("administrateur cree et login normalise", compte.login == "admin" and compte.est_admin)
verifier("plus en premier lancement", not bdd.premier_lancement())

print("\n=== 2. Authentification ===")
refus_attendu("mauvais mot de passe", lambda: services.authentifier("admin", "Mauvais*2026"))
refus_attendu("login inconnu", lambda: services.authentifier("inconnu", "Transport*2026"))
verifier("connexion admin", services.authentifier("admin", "Transport*2026").login == "admin")

mdp = services.creer_utilisateur("ambulancier1", par="admin")
verifier("mdp par defaut attribue", mdp == config.MDP_PAR_DEFAUT)
c = services.authentifier("ambulancier1", config.MDP_PAR_DEFAUT)
verifier("changement de mdp impose a la 1re connexion", c.doit_changer_mdp)
refus_attendu("refus de garder le mdp par defaut",
              lambda: services.changer_mot_de_passe("ambulancier1", config.MDP_PAR_DEFAUT,
                                                    config.MDP_PAR_DEFAUT, config.MDP_PAR_DEFAUT))
refus_attendu("refus si confirmation differente",
              lambda: services.changer_mot_de_passe("ambulancier1", config.MDP_PAR_DEFAUT,
                                                    "Ambulance*2026", "Ambulance*2027"))
services.changer_mot_de_passe("ambulancier1", config.MDP_PAR_DEFAUT, "Ambulance*2026", "Ambulance*2026")
verifier("mdp change, plus d'obligation",
         not services.authentifier("ambulancier1", "Ambulance*2026").doit_changer_mdp)

print("\n=== 3. Parametrage administrateur ===")
refus_attendu("saisie impossible sans parametrage",
              lambda: services.controler_saisie("1", dt.date.today(), "ST1", services.ALLER, 10))
refus_attendu("FINESS non numerique",
              lambda: services.enregistrer_parametres("abc", "Etablissement de demonstration", "admin"))
refus_attendu("FINESS trop long",
              lambda: services.enregistrer_parametres("1234567890", "x", "admin"))
services.enregistrer_parametres("123456789", "Etablissement de demonstration", "admin")
verifier("parametrage complet", services.configuration_complete())
etat = services.charger_export(force=True)
verifier(f"export charge ({len(etat.base.patients)} patients)", etat.disponible)
verifier("export trouve tout seul dans le dossier de travail", etat.chemin == EXPORT)

print("\n=== 4. Saisie controlee d'un transport ===")
base = etat.base
# patient avec un sejour en cours couvrant aujourd'hui
aujourdhui = dt.date.today()
patient = sejour = None
for p in base.patients.values():
    s = p.sejour_couvrant(aujourdhui)
    if s is not None:
        patient, sejour = p, s
        break
verifier(f"patient present trouve : {patient.libelle() if patient else 'AUCUN'}", patient is not None)

refus_attendu("n° de séjour inconnu",
              lambda: services.controler_saisie("ZZZ999", aujourdhui, "ST1", services.ALLER, 10))
refus_attendu("date dans le futur",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui + dt.timedelta(days=1), "ST1", services.ALLER, 10))
refus_attendu("date hors fenetre de conservation",
              lambda: services.controler_saisie(patient.numero_sejour, dt.date(2019, 5, 2), "ST1", services.ALLER, 10))
refus_attendu("forfait fantaisiste",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST9", services.ALLER, 10))
refus_attendu("distance nulle",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1", services.ALLER, 0))
refus_attendu("distance non numerique",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1", services.ALLER, "vingt"))
refus_attendu("distance aberrante",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1", services.ALLER, 5000))
refus_attendu("ST2 en aller simple (doit etre aller-retour)",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST2", services.ALLER, 10))
refus_attendu("ST1 en aller-retour (doit etre simple)",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1", services.ALLER_RETOUR, 10))

# patient connu mais non present a la date
clos = None
for p in base.patients.values():
    for s in p.sejours:
        if s.fin is not None and s.debut is not None:
            clos = (p, s.fin.date() + dt.timedelta(days=1))
            break
    if clos:
        break
if clos and clos[1] <= aujourdhui and clos[1] >= bdd.date_limite_conservation():
    refus_attendu("patient connu mais non hospitalise ce jour-la",
                  lambda: services.controler_saisie(clos[0].numero_sejour, clos[1], "ST1", services.ALLER, 10))

print("\n  -- saisies acceptees --")
a1 = services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1", services.ALLER, 18)
verifier(f"ST1 18 km -> classe {a1.classe.code}, total {a1.km_total:g} km", a1.classe.code == "01" and a1.km_total == 18)
a2 = services.controler_saisie(patient.numero_sejour, aujourdhui, "ST2", services.ALLER_RETOUR, 12)
verifier(f"ST2 12 km aller-retour -> {a2.km_total:g} km, classe {a2.classe.code}", a2.km_total == 24 and a2.classe.code == "07")
a3 = services.controler_saisie(patient.numero_sejour, aujourdhui, "ST3", services.ALLER, 12)
verifier(f"ST3 aller seul 12 km -> {a3.km_total:g} km, classe {a3.classe.code}", a3.km_total == 12 and a3.classe.code == "06")
a4 = services.controler_saisie(patient.numero_sejour, aujourdhui, "ST3", services.ALLER_RETOUR, "12,5")
verifier(f"ST3 aller-retour 12,5 km (virgule) -> {a4.km_total:g} km, classe {a4.classe.code}", a4.km_total == 25 and a4.classe.code == "07")
verifier(f"ligne ATIH de 63 caracteres : {a1.ligne_atih!r}", len(a1.ligne_atih) == 63)

services.enregistrer(a1, par="ambulancier1")
services.enregistrer(a2, par="ambulancier1")
verifier("2 transports enregistres", bdd.compter_transports() == 2)
a5 = services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1", services.ALLER, 18)
verifier(f"doublon signale ({len(a5.doublons)} deja saisi)", len(a5.doublons) == 1)

print("\n=== 4 bis. Trajets deduits des reponses utilisateur ===")
TE = services.trajets_effectues
cas_trajets = [
    ("ST1 : trajet simple impose",               ("ST1", None, None),   services.ALLER),
    ("ST2 : aller-retour impose",                ("ST2", None, None),   services.ALLER_RETOUR),
    ("ST3 aller transporte + retour transporte", ("ST3", True, True),   services.ALLER_RETOUR),
    ("ST3 aller transporte seul",                ("ST3", True, False),  services.ALLER),
    ("ST3 retour transporte seul",               ("ST3", False, True),  services.RETOUR),
    ("ST3 propres moyens aller + retour",        ("ST3", False, False), services.AUCUN),
    ("ST3 aller sans reponse",                   ("ST3", None, True),   services.INCOMPLET),
    ("ST3 retour sans reponse",                  ("ST3", True, None),   services.INCOMPLET),
]
for libelle, arguments, attendu in cas_trajets:
    obtenu = TE(*arguments)
    verifier(f"{libelle} -> {obtenu!r}", obtenu == attendu, f"attendu {attendu!r}")

print("\n  -- consequences a la saisie --")
refus_attendu("permission faite par ses propres moyens (aller et retour)",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST3",
                                                TE("ST3", False, False), 12))
refus_attendu("ST3 dont une question est sans reponse",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST3",
                                                TE("ST3", True, None), 12))

cas_km = [
    ("ST3 aller seul",     ("ST3", True, False), 12, 12, "06"),
    ("ST3 retour seul",    ("ST3", False, True), 12, 12, "06"),
    ("ST3 aller + retour", ("ST3", True, True),  12, 24, "07"),
    ("ST2 (toujours x2)",  ("ST2", None, None),  30, 60, "08"),
    ("ST1 (toujours x1)",  ("ST1", None, None),  30, 30, "02"),
]
for libelle, arguments, distance, km_attendu, classe_attendue in cas_km:
    apercu = services.controler_saisie(
        patient.numero_sejour, aujourdhui, arguments[0], TE(*arguments), distance
    )
    conforme = apercu.km_total == km_attendu and apercu.classe.code == classe_attendue
    verifier(
        f"{libelle} : {distance} km saisis -> {apercu.km_total:g} km retenus, "
        f"classe {apercu.classe.code}",
        conforme,
        f"attendu {km_attendu} km / classe {classe_attendue}",
    )

avant_aucun = bdd.compter_transports()
try:
    services.controler_saisie(patient.numero_sejour, aujourdhui, "ST3", services.AUCUN, 12)
except services.ErreurSaisie:
    pass
verifier("aucune ligne creee pour un transport non facturable",
         bdd.compter_transports() == avant_aucun)

print("\n=== 4 ter. Recherche limitee aux sejours en cours ===")
# La recherche par identite ne propose que les sejours en cours a la date du
# transport. Un dossier clos ne peut recevoir aucun transport : l'y faire
# figurer n'allongerait la liste que pour rien.
base_r = services.charger_export().base
jour_r = dt.date.today()

present_r = next(
    (p for p in base_r.patients.values() if p.sejour_couvrant(jour_r) is not None),
    None,
)
clos_r = next(
    (
        (p, s)
        for p in base_r.patients.values()
        if p.sejour_couvrant(jour_r) is None
        for s in p.sejours
        if s.debut is not None and s.fin is not None
    ),
    None,
)
verifier("jeu d'essai : un sejour en cours et un sejour clos",
         present_r is not None and clos_r is not None)

p_clos, s_clos = clos_r
verifier(f"« {p_clos.nom} » : sejour clos -> rien aujourd'hui",
         base_r.rechercher(jour_r, p_clos.nom, p_clos.prenom) == [])
dans_le_sejour = s_clos.debut.date() + dt.timedelta(days=1)
verifier(f"« {p_clos.nom} » : retrouve le {dans_le_sejour:%d/%m/%Y}",
         p_clos in base_r.rechercher(dans_le_sejour, p_clos.nom, p_clos.prenom))
verifier(f"« {present_r.nom} » : sejour en cours -> propose aujourd'hui",
         present_r in base_r.rechercher(jour_r, present_r.nom, present_r.prenom))
verifier("recherche sans identite -> aucun resultat",
         base_r.rechercher(jour_r) == [])

print("\n=== 5. Generation du fichier ATIH ===")
# La date de génération doit tomber après le mois des transports saisis,
# sinon la fenêtre d'export les laisse dehors. Le 15 du mois suivant convient
# quel que soit le jour où le test tourne : en décembre, c'est la règle de
# janvier qui prend le relais et la fenêtre couvre alors l'année entière.
date_generation = (aujourdhui.replace(day=1) + dt.timedelta(days=32)).replace(day=15)
debut, fin, nb = services.apercu_generation(date_generation)
print(f"  periode si generation le {date_generation:%d/%m/%Y} : "
      f"{debut:%d/%m/%Y} au {fin:%d/%m/%Y} ({nb} transport(s))")
f = services.generer_fichier("admin", date_generation)
verifier(f"fichier genere : {f.nom} ({f.nb_lignes} lignes)", f.nb_lignes == 2)
verifier(f"SHA-256 : {f.sha256[:32]}...", len(f.sha256) == 64)
verifier("fichier ecrit sur disque", f.chemin.exists())
verifier("empreinte sha256 ecrite a cote", f.chemin.with_suffix(".txt.sha256").exists())
contenu = f.chemin.read_bytes().decode("ascii")
lignes_fichier = contenu.split("\r\n")[:-1]
verifier(f"{len(lignes_fichier)} ligne(s), separateur CRLF", len(lignes_fichier) == 2)
verifier("toutes les lignes font 63 caracteres", all(len(l) == 63 for l in lignes_fichier))
print("  contenu :")
for l in lignes_fichier:
    d = atih.decouper_ligne(l)
    print(f"    {l!r}")
    print(f"       finess={d['finess']} presta={d['type_prestation']} sejour={d['num_sejour']!r} "
          f"date={d['date_transport']} forfait={d['code_forfait']} classe={d['classe_distance']}")
refus_attendu("generation sans donnees sur la periode",
              lambda: services.generer_fichier("admin", dt.date(2019, 6, 10)))

print("\n=== 5 bis. Points releves par la revue ===")

# une regeneration ne doit jamais ecraser un fichier deja transmis
premier = sorted(config.dossier_exports().glob("*.txt"))
sha_avant = {c.name: c.read_bytes() for c in premier}
f2 = services.generer_fichier("admin", date_generation)
verifier(f"regeneration -> nouveau nom {f2.nom}", f2.nom not in sha_avant,
         "le fichier precedent a ete ecrase")
for nom, contenu in sha_avant.items():
    chemin = config.dossier_exports() / nom
    verifier(f"fichier precedent {nom} intact",
             chemin.exists() and chemin.read_bytes() == contenu)

# le garde-fou kilometrique porte sur la distance saisie, pas sur le total
a_long = services.controler_saisie(patient.numero_sejour, aujourdhui, "ST2",
                                   services.ALLER_RETOUR, 1500)
verifier(f"aller-retour de 1500 km accepte -> {a_long.km_total:g} km retenus",
         a_long.km_total == 3000, "refuse a tort par le plafond de saisie")
refus_attendu("distance d'un trajet au-dela du plafond",
              lambda: services.controler_saisie(patient.numero_sejour, aujourdhui, "ST1",
                                                services.ALLER, 2500))

# la recherche doit retrouver un nom accentue tape avec ses accents
bdd.enregistrer_transport({
    "numero_sejour": "ACC-1", "nom": "LEFEVRE", "prenom": "NOEL", "date_naissance": None,
    "date_transport": aujourdhui.isoformat(), "code_forfait": "ST1",
    "trajets": services.ALLER, "km_aller": 10, "km_retour": 0, "km_total": 10,
    "classe_distance": "01", "commentaire": None,
    "cree_par": "test", "cree_le": bdd.maintenant()})
for terme in ("Lefèvre", "lefevre", "LEFEVRE", "noël", "ACC-1"):
    trouves = bdd.lister_transports(recherche=terme)
    verifier(f"recherche {terme!r} -> {len(trouves)} resultat(s)", len(trouves) >= 1)
verifier("recherche d'un terme absent -> aucun resultat",
         bdd.lister_transports(recherche="ZZZINCONNU") == [])
verifier("le joker % n'est pas interprete",
         bdd.lister_transports(recherche="%") == [])

print("\n=== 6. Purge 18 mois ===")
bdd.enregistrer_transport({
    "numero_sejour": patient.numero_sejour, "nom": "TEST", "prenom": "Ancien", "date_naissance": None,
    "date_transport": (bdd.date_limite_conservation() - dt.timedelta(days=1)).isoformat(),
    "code_forfait": "ST1", "trajets": services.ALLER, "km_aller": 5, "km_retour": 0,
    "km_total": 5, "classe_distance": "01", "commentaire": None,
    "cree_par": "test", "cree_le": bdd.maintenant()})
avant = bdd.compter_transports()
supprimes = bdd.purger()
verifier(f"purge : {supprimes} ligne(s) hors fenetre supprimee(s)", supprimes == 1 and bdd.compter_transports() == avant - 1)

print("\n=== 7. Dossier de travail ===")

verifier("emplacement : le dossier de travail porte la base",
         config.dossier_donnees() == TRAVAIL
         and config.chemin_bdd() == TRAVAIL / config.NOM_BDD
         and config.dossier_exports().parent == TRAVAIL)
verifier("emplacement : le poste garde ce qui ne concerne que lui",
         config.dossier_poste() == POSTE
         and config.chemin_journal_erreurs().parent == POSTE
         and config.chemin_secret_session().parent == POSTE
         and config.dossier_sessions().parent == POSTE)

# L'export est reconnu a son extension et a sa date, jamais a son nom.
recent = TRAVAIL / "zz_export_du_soir.csv"
shutil.copy2(EXPORT, recent)
futur = time.time() + 60
os.utime(recent, (futur, futur))
verifier("export : c'est le .csv le plus recent qui est retenu",
         services.fichier_export() == recent)
verifier("export : les autres .csv restent visibles",
         services.exports_disponibles() == [recent, EXPORT])
recent.unlink()
verifier("export : le fichier d'origine reprend la main",
         services.fichier_export() == EXPORT)

# Choix d'un dossier de travail : tout est controle avant d'etre memorise.
variable = os.environ.pop(config.VARIABLE_DONNEES)
config.oublier_dossier_donnees()
try:
    refus_attendu("dossier vide", lambda: services.definir_dossier_travail("   "))
    refus_attendu("chemin relatif", lambda: services.definir_dossier_travail("donnees"))
    refus_attendu("dossier parent inexistant",
                  lambda: services.definir_dossier_travail(str(TEMP / "absent" / "x")))
    intrus = TEMP / "un_fichier.txt"
    intrus.write_text("", encoding="utf-8")
    refus_attendu("fichier au lieu d'un dossier",
                  lambda: services.definir_dossier_travail(str(intrus)))

    cible = TEMP / "ailleurs"
    retenu = services.definir_dossier_travail(f'  "{cible}"  ')
    verifier("emplacement : dossier cree puis memorise",
             retenu == cible and cible.is_dir() and config.chemin_pointeur().is_file())
    verifier("emplacement : aucun temoin d'ecriture laisse derriere",
             not (cible / services.TEMOIN_ECRITURE).exists())
    verifier("emplacement : le pointeur est relu au lancement suivant",
             config.emplacement_choisi() == cible and config.dossier_donnees() == cible)
    verifier("emplacement : une base deja presente est reconnue",
             services.base_existante(TRAVAIL) and not services.base_existante(cible))
finally:
    os.environ[config.VARIABLE_DONNEES] = variable
    config.oublier_dossier_donnees()

verifier("emplacement : la variable d'environnement l'emporte sur le pointeur",
         config.dossier_donnees() == TRAVAIL)

# Un dossier injoignable ne doit pas faire tomber le programme : il produit un
# message, dont l'interface fait un ecran de reparation.
os.environ[config.VARIABLE_DONNEES] = str(TEMP / "un_fichier.txt" / "sous_dossier")
config.oublier_dossier_donnees()
verifier("emplacement : un dossier injoignable est signale, pas fatal",
         bool(config.probleme_emplacement()))
os.environ[config.VARIABLE_DONNEES] = variable
config.oublier_dossier_donnees()
verifier("emplacement : tout rentre dans l'ordre une fois le dossier joignable",
         not config.probleme_emplacement())

print(f"\n===== {ok} controles OK, {fail} echec(s) =====")
sys.exit(1 if fail else 0)
