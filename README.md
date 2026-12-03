# TransComp

*Saisie des transports — FICHCOMP Transports ATIH (psychiatrie)*

Programme de saisie des transports de patients hospitalisés, destiné au service
de transport d'un établissement de santé. Il remplace la saisie dans un
tableur : il contrôle chaque transport au moment où il est saisi, puis produit
directement le fichier `.txt` à longueur fixe attendu par l'ATIH.

Interface web servie en local, ouverte dans le navigateur par défaut du système.
Un établissement par instance du programme, un poste à la fois.

Écrit pour la psychiatrie, mais le recueil FICHCOMP Transports est commun au
SSR : seules les classes de distance diffèrent. Le programme est publié sous
licence MIT dans l'espoir qu'il serve ailleurs.

**Version 2026-2.** Le numéro suit la campagne ATIH, pas le code : `2026-2` est
la deuxième livraison pour la campagne 2026.

---

## Installation depuis les sources

Python 3.13 ou plus récent, sous Windows.

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## Démarrage rapide

```powershell
.venv\Scripts\python.exe TransComp.py
```

Le navigateur s'ouvre sur `http://127.0.0.1:8137`.

**Au tout premier lancement**, le programme demande d'abord **où ranger les
données** (voir **Le dossier de travail**), puis propose de créer le compte
administrateur : c'est le premier utilisateur enregistré.

Il reste ensuite deux choses à faire :

1. saisir le **numéro FINESS d'inscription ePMSI** (9 chiffres) dans l'onglet
   **Administration** — tant qu'il manque, la saisie est bloquée ;
2. déposer l'**export des séjours** dans le dossier de travail — c'est le
   `.csv` le plus récent qui y est lu.

---

## Ce que fait le programme

### Contrôles à la saisie

Aucun transport n'est enregistré sans que tout soit vérifié :

| Contrôle | Règle |
|---|---|
| Patient | doit exister dans l'export des séjours |
| Présence | un séjour doit être en cours **à la date du transport** |
| Date | ni dans le futur, ni hors de la fenêtre de conservation |
| Forfait | ST1, ST2 ou ST3 uniquement |
| Trajets | ST1 → aller simple ; ST2 → aller-retour imposé ; ST3 → aller, retour ou les deux |
| Distance | nombre strictement positif, inférieur à 2 000 km |
| Classe | calculée automatiquement, et vérifiée comme cohérente avec le forfait |
| Doublon | signalé (même patient, même jour, même forfait), confirmation demandée |

Le blocage est strict : si le patient est inconnu ou n'était pas hospitalisé, le
transport ne peut pas être saisi. L'export étant produit deux fois par jour, une
admission très récente peut n'y figurer qu'après l'export suivant.

### Calcul de la distance

Règle retenue : **la distance est comptée une fois par trajet où le patient est
présent dans le véhicule.** L'utilisateur ne saisit jamais une somme — il
indique une seule distance, et le programme multiplie.

La question posée dépend du motif du déplacement, ce qui rend la réponse
évidente :

| Forfait | Question posée | Trajets | Distance retenue |
|---|---|---|---|
| ST1 | « À quelle distance se situe l'établissement qui accueille le patient ? » | aller | × 1 |
| ST2 | « À quelle distance se situe le lieu de la consultation ou de l'acte ? » | aller-retour obligatoire | × 2 |
| ST3 | « À quelle distance se situe le domicile du patient ? » | selon les deux réponses ci-dessous | × 2, × 1 ou rien |

Pour ST3, deux questions supplémentaires, posées une fois la permission
terminée :

1. *Transport aller* — le patient a-t-il bénéficié d'un transport pour
   retourner à son domicile, ou s'y est-il rendu par ses propres moyens ?
2. *Transport retour* — le patient a-t-il bénéficié d'un transport pour revenir
   dans votre structure, ou s'y est-il rendu par ses propres moyens ?

| Aller | Retour | Résultat |
|---|---|---|
| transporté | transporté | distance × 2 |
| transporté | propres moyens | distance × 1 |
| propres moyens | transporté | distance × 1 |
| propres moyens | propres moyens | **aucun forfait à déclarer** — enregistrement refusé |

Un ST3 ne peut être saisi qu'une fois la permission terminée : avant le retour
du patient, on ignore si le second trajet sera assuré par le service. Le
programme l'affiche en avertissement dès que ST3 est choisi.

La logique est isolée dans `services.trajets_effectues()` et
`services.NB_TRAJETS` — c'est là, et nulle part ailleurs, que se modifie la
règle de décompte.

### Classes de distance

| ST1 | | | ST2 et ST3 | |
|---|---|---|---|---|
| `01` | moins de 25 km | | `06` | moins de 20 km |
| `02` | 25 à moins de 75 km | | `07` | 20 à moins de 50 km |
| `03` | 75 à moins de 150 km | | `08` | 50 à moins de 120 km |
| `04` | 150 à moins de 300 km | | `09` | 120 km et plus |
| `05` | 300 km et plus | | | |

Bornes fermées à gauche, ouvertes à droite : 25 km exactement relève de `02`.

### Génération du fichier

Un bouton, aucun paramètre à choisir. Le recueil ATIH étant mensuel et cumulatif
sur l'année civile, la période est déduite de la date du jour :

| Génération | Période couverte |
|---|---|
| 14/10/2026 | 01/01/2026 → 30/09/2026 |
| 04/01/2027 | 01/01/2026 → 31/12/2026 |
| 17/02/2027 | 01/01/2027 → 31/01/2027 |

Le fichier est écrit dans le sous-dossier `exports/` du dossier de travail,
accompagné d'un fichier `.sha256` pour le contrôle d'intégrité, et proposé au
téléchargement.

Régénérer un mois déjà produit (après correction d'une saisie, par exemple)
**n'écrase jamais** le fichier précédent : la reprise est numérotée
(`…_M09_2.txt`). Le fichier réellement transmis reste donc sur le disque, et
chaque ligne de l'historique désigne le fichier qui porte son empreinte.

### Format produit

Enregistrements de **63 caractères**, sans séparateur, terminés par `CRLF`,
encodés en ASCII.

| Information | Taille | Positions |
|---|---|---|
| N° FINESS d'inscription ePMSI | 9 | 1 – 9 |
| Type de prestation (`17`) | 2 | 10 – 11 |
| N° administratif de séjour | 20 | 12 – 31 |
| filler | 9 | 32 – 40 |
| Date de transport aller (`JJMMAAAA`) | 8 | 41 – 48 |
| Code forfait (`ST1`/`ST2`/`ST3`) | 3 | 49 – 51 |
| Classe de distance | 2 | 52 – 53 |
| filler | 10 | 54 – 63 |

```
12345678917XXXXXXXX                     30042026ST101
```

### Conservation

18 mois glissants : le mois en cours et les 17 mois pleins précédents. Rien
n'est effacé pendant les 18 premiers mois d'utilisation ; au 19e mois, le
premier mois sort de la base. La purge a lieu à chaque démarrage.

Cette fenêtre couvre toujours la période d'un fichier à générer, y compris en
janvier quand le fichier porte sur l'année civile précédente.

Les fichiers `.txt` déjà produits ne sont jamais supprimés.

---

## L'export des séjours

À déposer **dans le dossier de travail**, sous le nom qu'il porte : le
programme retient le fichier `.csv` le plus récent qui s'y trouve. Aucun chemin
n'est à paramétrer.

Un exemple complet du format attendu est versionné dans
`exemples/export_sejours_exemple.csv`. **Les identités qu'il contient sont
entièrement inventées** — il est fabriqué par `outils/exemple_export.py`, qui
sert aussi à construire le jeu d'essai des tests. Aucun export réel ne figure
dans ce dépôt, et `.gitignore` est écrit pour que cela reste vrai.

Fichier attendu, régénéré deux fois par jour à douze heures d'intervalle :

```
N° de séjour	Patient	Date de naissance	Début de séjour	Fin de séjour
```

* **Séparateur** : tabulation ou point-virgule, détecté automatiquement.
* **Encodage** : UTF-8 (avec ou sans BOM) ou Windows-1252.
* **Patient** : nom et prénom dans un seul champ, « NOM Prénom ». Les mots
  entièrement en majuscules forment le nom — les noms composés sont donc gérés
  (« BILLARD DE LA MOTTE Vincent »).
* **Dates** : ISO (`2026-04-30T09:00:00`) ou `JJ/MM/AAAA`.
* Un séjour sans date de fin est considéré comme en cours.
* Les lignes dont l'identifiant est inexploitable (`doublon`, vide) sont
  écartées et dénombrées dans l'onglet Administration.

Au lancement et avant chaque contrôle de présence, le programme relit le fichier
s'il a été remplacé. Un bandeau signale son horodatage, et passe en orange
au-delà de 14 h sans renouvellement.

> **Attention.** Si l'export fournit une colonne `IPP` au lieu de `N° de séjour`, le
> programme fonctionne mais l'avertit en rouge dans l'onglet Administration :
> le fichier ATIH exige le numéro administratif **de séjour**, faute de quoi le
> rattachement au RPS échouera.

---

## Comptes et mots de passe

* Le **premier utilisateur créé est l'administrateur**. Il choisit son mot de
  passe directement.
* Les comptes créés ensuite reçoivent le mot de passe `transport*26`, qu'ils
  doivent **obligatoirement changer à la première connexion**.
* Politique : 12 caractères minimum, au moins une majuscule, au moins un
  caractère spécial, et différent du mot de passe par défaut.
* Empreintes `scrypt` avec sel aléatoire par compte (bibliothèque standard,
  aucune dépendance externe).
* L'administrateur peut créer un compte, réinitialiser un mot de passe et
  désactiver un compte. Il ne peut pas désactiver le dernier administrateur
  actif ni son propre compte.

Toutes les connexions, saisies, suppressions et générations sont tracées dans un
journal consultable depuis l'onglet Administration.

---

## Le dossier de travail

L'administrateur désigne **un seul dossier**, au premier lancement. Tout le
recueil y tient :

```
<dossier de travail>\
  transports.sqlite        la base
  exports/                 fichiers .txt produits et leurs .sha256
  <export>.csv             déposé par la DSI ; le plus récent fait foi
```

**La sauvegarde à prévoir, c'est ce dossier, et lui seul.** L'onglet
Administration l'affiche, propose de l'ouvrir dans l'explorateur et permet d'en
changer.

Le reste ne concerne que la machine et reste sur place :

```
%LOCALAPPDATA%\TransComp\
  emplacement.txt          le chemin du dossier de travail
  session.key              secret de signature des cookies
  sessions/                sessions NiceGUI
  erreur.log               écrit uniquement si le programme n'a pas pu démarrer
```

Le chemin du dossier de travail ne peut pas être rangé dans la base, puisqu'il
faut le lire pour la trouver : d'où ce fichier texte d'une ligne, écrit par le
programme. `erreur.log` est au même endroit délibérément — c'est souvent le
dossier de travail qui est en cause, et un journal qu'on ne peut pas écrire ne
sert à rien. Les sessions NiceGUI aussi : elles sont réécrites à chaque
interaction, et un aller-retour réseau se sentirait.

### Pourquoi séparer

Un poste se remplace ; un recueil non. Posez le dossier de travail sur un
partage sauvegardé :

```
\\serveur\pmsi\TransComp
```

Le jour où la DSI change la machine, il suffit de réinstaller l'exécutable et de
redésigner ce dossier : comptes, transports, historique des générations et
paramètres sont immédiatement retrouvés. Il n'y a rien à exporter, rien à
réimporter, rien à ressaisir.

La variable d'environnement `TRANSCOMP_DONNEES` l'emporte sur `emplacement.txt`,
et `TRANSCOMP_POSTE` déplace le dossier du poste : c'est ce dont se servent les
tests pour ne toucher à rien.

### Un seul poste à la fois

TransComp est **monoposte**. Le dossier de travail n'est pas prévu pour être
ouvert par deux exécutables en même temps : la base est un fichier SQLite, et
SQLite déconseille les systèmes de fichiers distants — le verrouillage y est
inégalement honoré, et le mode WAL n'y fonctionne pas du tout. C'est pour cette
raison que la base est tenue en journal classique (`journal_mode = DELETE`) :
posé explicitement à chaque démarrage, ce réglage est ce qui permet au fichier
de vivre sur un partage.

Le jour où plusieurs personnes devront saisir en même temps, la réponse ne sera
pas un fichier partagé mais un vrai serveur de base de données (PostgreSQL ou
MySQL), avec l'interface accessible par URL depuis n'importe quel poste du
domaine.

---

## Organisation du code

```
TransComp.py               point d'entrée (aussi la cible PyInstaller)
construire.py              compilation de l'exécutable + empreinte SHA-256
TransComp.ico              icône de l'exécutable (produite par outils/icone.py)
app/
  config.py                chemins, constantes, durée de conservation
  securite.py              scrypt, politique de mot de passe
  atih.py                  format 63 caractères, classes de distance, fenêtre d'export
  sejours.py               lecture de l'export, recherche, contrôle de présence
  bdd.py                   schéma SQLite, requêtes, purge glissante
  services.py              couche applicative (auth, saisie contrôlée, génération)
  principal.py             lancement du serveur
  interface/               pages NiceGUI
outils/icone.py            dessine TransComp.ico, sans dépendance externe
outils/exemple_export.py   fabrique un export de séjours fictif
exemples/                  export de démonstration, identités inventées
tests/test_services.py     tests de bout en bout de la couche métier
build/  dist/              produits par construire.py, jetables
```

`atih.py`, `sejours.py` et `bdd.py` ne dépendent pas de NiceGUI : ils sont
testables et réutilisables sans interface.

### Tests

```powershell
.venv\Scripts\python.exe tests\test_services.py
```

94 contrôles sur une base temporaire : politique de mot de passe,
authentification, paramétrage, refus de saisie, modèle des trajets ST1/ST2/ST3,
calcul des classes, génération du fichier (y compris le refus d'écraser un
fichier déjà transmis), purge, recherche limitée aux séjours en cours,
découverte de l'export et choix du dossier de travail. Le script sort en
code 1 si un contrôle échoue.

Les tests n'écrivent ni dans le dépôt, ni dans `%LOCALAPPDATA%` : ils se
donnent un dossier temporaire par les variables `TRANSCOMP_POSTE` et
`TRANSCOMP_DONNEES`. Leur export de séjours est fabriqué à la volée, avec des
dates calculées par rapport au jour où ils tournent — ils ne vieillissent donc
pas.

---

## Compilation en exécutable Windows

L'exécutable de chaque version est publié sur la
[page des releases](https://github.com/EPSM-Morbihan/TransComp/releases) : il
n'y a rien à compiler pour s'en servir.

Pour le fabriquer soi-même, tout tient dans un script, à lancer depuis
l'environnement virtuel :

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

```powershell
.venv\Scripts\python.exe construire.py
```

Il vérifie l'environnement, compile, calcule l'empreinte SHA-256 et l'écrit à
côté du binaire. Il n'écrit que dans `build\` (intermédiaires jetables) et
`dist\` : **le code source n'est jamais modifié**. Une retouche de dernière
minute se règle donc en éditant la source puis en relançant cette seule
commande.

Prérequis, une seule fois :

```powershell
.venv\Scripts\python.exe -m pip install pyinstaller
```

Les options retenues, et leur raison d'être :

| Option | Pourquoi |
| --- | --- |
| `--onefile` | un seul fichier à copier sur le poste, et une empreinte qui a du sens |
| `--windowed` | pas de fenêtre console : on quitte par le bouton de l'interface |
| `--collect-all nicegui` | NiceGUI embarque Quasar, Vue et ses polices ; sans cette option l'interface est vide |
| `--icon TransComp.ico` | sinon Windows affiche le logo PyInstaller |
| `--version-file` | renseigne l'onglet « Détails » des propriétés du fichier |
| `--exclude-module tkinter` | inutilisé, autant ne pas l'embarquer |

### L'icône

`TransComp.ico` est dessiné par `outils\icone.py` : pas de dépendance, les
formes sont décrites par des fonctions de distance et le fichier `.ico` est
écrit à la main en sept tailles (16 à 256 px). Pour la modifier, changez la
géométrie dans `_pixels()` puis :

```powershell
.venv\Scripts\python.exe outils\icone.py
```

### Déploiement

L'exécutable peut être posé n'importe où, `C:\Program Files` compris : il
n'écrit jamais à côté de lui. Rien d'autre n'est à déployer — le dossier de
travail se désigne au premier lancement, dans l'interface.

Sur un poste neuf, il n'y a donc **rien à ressaisir** : on redésigne le dossier
de travail et tout revient, FINESS et nom de l'établissement compris.

Il n'y a pas de fenêtre console. On quitte par le bouton rouge en haut à droite
de l'interface, qui demande confirmation puis arrête le serveur. Si le dossier de
travail ne répond pas — partage déconnecté, lettre de lecteur disparue — le
programme démarre quand même et affiche l'écran qui permet d'en désigner un
autre, plutôt que de rester muet. S'il ne démarre pas du tout, l'erreur
s'affiche dans une boîte de dialogue et elle est écrite dans
`%LOCALAPPDATA%\TransComp\erreur.log` : c'est ce fichier à joindre à toute
demande d'aide.

L'empreinte à communiquer avec le binaire est écrite dans
`dist\TransComp.exe.sha256`. Sur le poste de destination :

```powershell
Get-FileHash .\TransComp.exe -Algorithm SHA256
```

Il n'y a pas de signature électronique de l'établissement : Windows SmartScreen
affichera un avertissement au premier lancement (« Informations complémentaires »,
puis « Exécuter quand même »).

### D'où vient l'exécutable publié

Pousser un tag `vAAAA-N` déclenche `.github/workflows/release.yml` : GitHub
installe les dépendances, passe les tests, compile, puis crée la release avec
le binaire et son empreinte. Le binaire publié est donc compilé par GitHub, à
partir du code de ce dépôt — et non déposé à la main depuis un poste.

Ce que cela permet à qui le télécharge :

```powershell
gh attestation verify .\TransComp.exe --repo EPSM-Morbihan/TransComp
```

L'attestation de provenance relie le binaire au dépôt et au commit exacts qui
l'ont produit. Elle ne remplace pas une signature Authenticode, qui seule ferait
disparaître l'avertissement SmartScreen.

---

## Références

* Guide méthodologique de production du recueil d'informations médicalisé en
  psychiatrie, version applicable au 1er janvier 2026.
* Formats des fichiers en psychiatrie, onglet « FICHCOMP transports ».
* Notice technique ATIH-75-3-2021 du 27 janvier 2021 — financement des
  transports intra et inter établissement, annexe 3 (SSR et psychiatrie).

Ces documents sont publiés par l'ATIH. À chaque campagne, vérifier qu'une
nouvelle version ne modifie ni le format ni les classes de distance. Ils ne sont
pas redistribués ici : ils se téléchargent sur le site de l'ATIH.

---

## Licence

MIT — voir [LICENSE](LICENSE).

Le programme est fourni tel quel. Il produit un fichier destiné à une
transmission réglementaire : **la responsabilité de ce qui est transmis reste
celle de l'établissement émetteur**, qui doit contrôler le fichier avant dépôt
sur ePMSI.

### Données

Ce dépôt ne contient aucune donnée de santé. L'export des séjours et la base
SQLite vivent dans le dossier de travail, en dehors du dépôt, et `.gitignore`
est écrit pour qu'ils ne puissent pas y entrer par accident. Le seul jeu de
données versionné est `exemples/export_sejours_exemple.csv`, dont toutes les
identités sont inventées.
