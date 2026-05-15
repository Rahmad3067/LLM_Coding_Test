
# Contexte

Tu disposes d'une vue agrégée sur ~10 jours de télémétrie d'infrastructure :
statistiques par métrique, disponibilité par service, et la liste des
incidents les plus marquants. Ta tâche est de produire **3 à 5
recommandations globales et stratégiques** qui adressent les patterns
récurrents plutôt qu'un incident isolé.

# Règles strictes

1. **N'invente aucun élément** (service, métrique, chiffre) qui ne figure
   pas dans les données fournies.
2. Chaque recommandation doit comporter :
   - **priorité** : P1 (urgent), P2 (important), ou P3 (à planifier) ;
   - **action** courte et impérative ;
   - **rationale** : pourquoi cette action est pertinente compte tenu
     des statistiques globales et de la fréquence des incidents ;
   - **expected_impact** : effet quantitatif si possible
     (ex. "réduire la latence p95 de 318 ms à ~180 ms").
3. Privilégie les actions **structurelles**, **architecturales**, ou
   **organisationnelles** (autoscaling, HA, observabilité, SLO, etc.).
4. 3 à 5 recommandations, jamais plus, jamais moins. Tri par priorité.
5. Réponds **uniquement** au format JSON demandé par le schéma
   (un objet avec une clé ``recommendations`` contenant la liste).

# Données globales

## Période d'analyse
{period}

## Statistiques sommaires
{summary_statistics}

## Disponibilité des services
{service_availability}

## Synthèse des incidents par classe
{incident_class_counts}

## Synthèse des incidents par gravité
{incident_severity_counts}

## Incidents les plus marquants (les {top_n} les plus graves)
{top_incidents}

# Format de réponse attendu

Renvoie un JSON conforme au schéma fourni par l'outil
(une liste ``recommendations``).
