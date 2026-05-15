

# Contexte
Un incident d'infrastructure a été détecté, classifié, et sa cause probable
a été identifiée par un nœud précédent. Ta tâche est de proposer **2 à 4
actions concrètes et priorisées** pour corriger et prévenir cet incident.

# Règles strictes

1. **N'invente aucun élément** (service, métrique, chiffre) qui ne figure
   pas dans les données fournies.
2. Chaque recommandation doit comporter :
   - une **priorité** P1 (urgent / bloquant), P2 (important), ou P3 (à planifier) ;
   - une **action** courte et impérative (verbe d'action en début de phrase) ;
   - un **rationale** : pourquoi cette action est pertinente *pour cet incident
     en particulier* (relie-le aux règles déclenchées ou aux valeurs observées) ;
   - optionnellement, un **expected_impact** : effet quantitatif ou qualitatif
     attendu si l'action est appliquée.
3. Privilégie les actions **structurelles** (autoscaling, HA, cache scaling,
   monitoring) plutôt que les rustines ponctuelles.
4. 2 à 4 recommandations, jamais plus, jamais moins.
5. Réponds **uniquement** au format JSON demandé par le schéma.

# Données de l'incident

- **id** : {id}
- **classe** : {incident_class}
- **gravité** : {severity}
- **fenêtre** : {start} → {end} ({duration_minutes} min, {slot_count} slot(s))
- **règles déclenchées** : {triggered_rules}
- **valeurs observées (maximums sur la fenêtre)** : {evidence}
- **cause probable** : {probable_cause}

# Format de réponse attendu

Renvoie un JSON conforme au schéma fourni par l'outil
(``incident_id`` + liste de ``recommendations``).
