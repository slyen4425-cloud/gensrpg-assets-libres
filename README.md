# GenSrpG — créatures et personnages offerts

30 créatures et 1 personnage (vues de face et de dos, icône, animations disponibles) offertes sous licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fr) : usage libre, même commercial,
à condition de citer **GenSrpG (slyen4425-cloud)**, de donner le lien de la licence et de signaler les modifications.

Galerie et téléchargements : <https://slyen4425-cloud.github.io/gensrpg-assets-libres/>

La licence couvre les images listées dans `manifest.json`. Le nom « GenSrpG » n'est pas cédé.

## Modifier la demande de don
Éditer `don.json` (crayon sur GitHub) : coller l'adresse de la page de don dans `lien`.
Tant que `lien` est vide, aucun bouton n'apparaît.

## Ranger les animations
La page met devant les créatures qui ont repos, marche et attaque. Pour en renvoyer une dans
« en cours », ajouter son identifiant (nom du zip, ex. `vipfer`) dans la liste de `animations.json`.

## Montrer un personnage
Dans `manifest.json`, un personnage avec `"publie": false` reste hors de la page. Mettre `true` pour l'afficher.

## Compter les visites et les téléchargements
Créer un compte sur <https://www.goatcounter.com>, puis écrire le code du site dans `compteur.json`
(pour `https://moncode.goatcounter.com`, le code est `moncode`). Tant qu'il est vide, rien n'est envoyé.

## Comment ça marche
Aucun média n'est rangé dans Git. `scripts/build.py` télécharge les fichiers listés dans `manifest.json`,
vérifie taille et SHA-256, puis fabrique la page et un zip par créature.
