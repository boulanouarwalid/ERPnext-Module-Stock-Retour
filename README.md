# StockRetour

Application Frappe pour ERPNext v15. Elle suit les retours clients depuis la livraison d’origine jusqu’à l’avoir et à la clôture.

## Installation

Sur un Bench avec Frappe et ERPNext v15, démarrez `bench start` dans un terminal. Dans un second terminal, depuis le dossier Bench :

```bash
bench get-app https://github.com/boulanouarwalid/ERPnext-Module-Stock-Retour.git
bench --site stockretour.localhost install-app stock_retour
bench --site stockretour.localhost migrate
```

Remplacez `stockretour.localhost` par le nom de votre site. Dans **Stock Return Settings**, renseignez la société et deux entrepôts distincts, l’un pour la quarantaine et l’autre pour le stock vendable. Le premier sert de référence pour créer un entrepôt ERPNext par dossier, sous le même parent. Étiquetez les colis avec le numéro du dossier. Les bons historiques restent liés à leur entrepôt d’origine.

L’application livre les trois rôles StockRetour et leurs permissions sur ses DocTypes.
Attribuez **Stock Retour Service Client**, **Stock Retour Magasin** ou **Stock Retour Comptabilité** aux utilisateurs. Attribuez aussi les droits ERPNext de lecture des documents liés et de validation des opérations de stock ou des avoirs selon leur fonction. Les permissions personnalisées d’un site existant restent prioritaires.

Ouvrez le Workspace **StockRetour** dans la barre latérale.

## Recette manuelle

Créez un article stocké sans lot ni numéro de série et livrez 10 unités dans son unité de stock. Depuis cette livraison validée, créez et validez la facture sans mise à jour du stock.

| Étape | Action | Résultat attendu |
| --- | --- | --- |
| Service client | Chargez la livraison et autorisez le retour de 3 unités. | Le dossier devient Autorisé. Le solde disponible est 7. |
| Magasin | Réceptionnez 2 unités, puis 1 unité sur le même dossier. | Deux bons distincts alimentent la quarantaine du dossier. Le dossier est prêt pour le contrôle à 3 reçues. |
| Contrôle | Saisissez 2 unités revendables. | Deux unités sont transférées vers le stock vendable. Une reste en quarantaine. |
| Comptabilité | Créez un avoir de 3 unités depuis la facture, sans mise à jour du stock. Rattachez-le et clôturez le dossier. | Le dossier devient Clôturé et disparaît du rapport des dossiers en attente. |

Si le dernier colis ne viendra pas, utilisez **Terminer la réception** après le premier colis pour libérer le reliquat autorisé. Au passage en attente d’avoir, le module enregistre la date et trie le rapport du plus ancien au plus récent. Les dossiers historiques sans date certaine restent visibles en bas de la liste.

Pendant une réservation, le magasin réceptionne depuis le dossier StockRetour. Pour une vente issue d’une livraison, l’avoir doit être créé sans mise à jour de stock. Le bouton **Détacher l’avoir** libère la référence avant clôture et exige un motif visible dans la chronologie. L’avoir ERPNext demeure valide et doit être traité dans ERPNext si une correction comptable est nécessaire.

## Test automatisé

Sur un site de test dédié, avec Frappe et ERPNext v15 :

```bash
bench --site stockretour-audit.localhost set-config allow_tests true
bench --site stockretour-audit.localhost run-tests --app stock_retour --module stock_retour.stock_retour.doctype.stock_return_request.test_stock_return_request
```

Le test crée ses propres documents et vérifie le retour complet, les quantités en stock, l’absence de deuxième mouvement lors de l’avoir, le refus de 8 unités avec un solde de 7 et la protection des justificatifs liés. La préparation standard des tests ERPNext modifie les données de test du site. Utilisez un site dédié.

## Cas d’erreur

| Cas | Résultat attendu |
| --- | --- |
| Facture du même client liée à une autre livraison | La sauvegarde du dossier est refusée. |
| Demande de 8 unités avec un solde de 7 | L’autorisation est bloquée. |
| Réception de 4 unités pour 3 autorisées | Le dossier reste Autorisé et aucun bon de retour n’est créé. |
| Répétition de la même opération de réception | Le bon déjà validé est réutilisé. Un nouveau colis ouvre une opération distincte. |
| Contrôle de 4 unités revendables pour 3 reçues | Aucun transfert n’est créé. |
| Avoir portant sur 2 unités pour 3 reçues | Le rattachement est refusé. |
| Clôture sans avoir ou demandée par le magasinier | La clôture est refusée. |
| Livraison en carton alors que l’unité de stock est la pièce | La ligne est exclue dès le chargement. |
| Annulation d’un justificatif lié à un retour actif ou clôturé | ERPNext bloque l’action pour préserver la cohérence du dossier. |
