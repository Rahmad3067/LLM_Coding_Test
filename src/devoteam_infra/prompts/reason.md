
# Contexte

Un pipeline déterministe a déjà détecté un incident à partir de métriques de
télémétrie (CPU, mémoire, latence, etc.) et des statuts de services
(base de données, passerelle API, cache). Ta tâche est **uniquement** de
formuler la cause probable de cet incident, en t'appuyant strictement sur
les règles déclenchées et les valeurs observées qui te sont fournies.

# Règles strictes

1. **N'invente aucune métrique, aucun chiffre, aucun service** qui ne
   figure pas explicitement dans les données ci-dessous.
2. Limite-toi à **1 à 2 phrases**. Sois précis : nomme les signaux qui
   convergent vers ta conclusion.
3. Si plusieurs causes sont possibles, mentionne la plus probable et
   éventuellement une alternative ("probablement A, possiblement B").
4. N'inclus **pas** de recommandations ici — un autre nœud s'en occupe.
5. Réponds **uniquement** au format JSON demandé par le schéma.

# Catalogue des classes d'incident (pour t'orienter)

- **overload_spike** : saturation simultanée CPU/mémoire/latence/disque/
  température → typiquement un nœud applicatif sous-dimensionné face à un
  pic de charge.
- **gateway_cache_degradation** : passerelle API et cache dégradés
  simultanément, charge CPU normale → typiquement une tempête d'éviction
  du cache provoquant des miss en cascade sur la passerelle.
- **db_outage** : base de données offline alors que la charge est nominale
  → typiquement un problème de connectivité, de pool de connexions,
  ou de bascule HA défaillante.
- **mixed** : combinaison qui ne rentre pas proprement dans les catégories
  ci-dessus — explique le pattern le plus saillant.

# Données de l'incident

- **id** : {id}
- **classe** : {incident_class}
- **gravité** : {severity}
- **fenêtre** : {start} → {end} ({duration_minutes} min, {slot_count} slot(s))
- **règles déclenchées** : {triggered_rules}
- **valeurs observées (maximums sur la fenêtre)** : {evidence}

# Format de réponse attendu

Renvoie un JSON conforme au schéma fourni par l'outil
(``incident_id`` + ``probable_cause``).
