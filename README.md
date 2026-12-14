# StockRetour

Application Frappe pour ERPNext v15. Elle suit les retours clients depuis la livraison d’origine jusqu’à l’avoir et à la clôture.

## Installation

Sur un Bench avec Frappe et ERPNext v15, démarrez `bench start` dans un terminal. Dans un second terminal, depuis le dossier Bench :

```bash
bench get-app https://github.com/boulanouarwalid/ERPnext-Module-Stock-Retour.git
bench --site stockretour.localhost install-app stock_retour
bench --site stockretour.localhost migrate
```

Remplacez `stockretour.localhost` par le nom de votre site. Dans **Stock Return Settings**, renseignez la société et deux entrepôts distincts, l’un pour la quarantaine et l’autre pour le stock vendable.

Configurez les rôles **Stock Retour Service Client**, **Stock Retour Magasin** et **Stock Retour Comptabilité** dans **Role** et **Role Permission Manager**. Donnez au service client les droits de lecture, création et modification sur **Stock Return Request**, au magasin et à la comptabilité les droits de lecture et modification, et à la comptabilité le droit **Report**. Attribuez aussi les droits ERPNext nécessaires à la lecture des documents liés et à la validation des opérations de stock ou des avoirs.

Ouvrez le Workspace **StockRetour** dans la barre latérale.

## Recette manuelle

Créez un article stocké sans lot ni numéro de série et livrez 10 unités dans son unité de stock. Depuis cette livraison validée, créez et validez la facture sans mise à jour du stock.

| Étape | Action | Résultat attendu |
| --- | --- | --- |
| Service client | Chargez la livraison et autorisez le retour de 3 unités. | Le dossier devient Autorisé. Le solde disponible est 7. |
| Magasin | Réceptionnez 3 unités en quarantaine. | Un bon de retour validé ajoute 3 unités à la quarantaine. |
| Contrôle | Saisissez 2 unités revendables. | Deux unités sont transférées vers le stock vendable. Une reste en quarantaine. |
| Comptabilité | Créez un avoir de 3 unités depuis la facture, sans mise à jour du stock. Rattachez-le et clôturez le dossier. | Le dossier devient Clôturé et disparaît du rapport des dossiers en attente. |

## Cas d’erreur

| Cas | Résultat attendu |
| --- | --- |
| Facture du même client liée à une autre livraison | La sauvegarde du dossier est refusée. |
| Demande de 8 unités avec un solde de 7 | L’autorisation est bloquée. |
| Réception de 4 unités pour 3 autorisées | Le dossier reste Autorisé et aucun bon de retour n’est créé. |
| Nouvelle tentative de réception après succès | Le bon déjà validé est réutilisé. |
| Contrôle de 4 unités revendables pour 3 reçues | Aucun transfert n’est créé. |
| Avoir portant sur 2 unités pour 3 reçues | Le rattachement est refusé. |
| Clôture sans avoir ou demandée par le magasinier | La clôture est refusée. |
