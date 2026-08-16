from __future__ import annotations

import json
from uuid import UUID

import psycopg

from uveriq.graph import GraphProjection


def _agtype_uuid(value: object) -> UUID:
    text = str(value)
    parsed = json.loads(text) if text.startswith('"') else text
    return UUID(str(parsed))


class ApacheAgeGraphBackend:
    def __init__(self, database_url: str, *, graph_name: str = "uveriq") -> None:
        if graph_name != "uveriq":
            raise ValueError("Only the managed AGE graph is available")
        self._database_url = database_url
        self._graph_name = graph_name

    @staticmethod
    def _prepare(connection: psycopg.Connection[object]) -> None:
        connection.execute("load 'age'")
        connection.execute('set search_path = ag_catalog, "$user", public')

    def upsert(self, projection: GraphProjection) -> None:
        knowledge_base_id = str(projection.knowledge_base_id)
        with psycopg.connect(self._database_url) as connection:
            self._prepare(connection)
            for entity in projection.entities:
                entity_id = str(entity.id)
                connection.execute(
                    f"""
                    select * from cypher('{self._graph_name}', $$
                      merge (entity:Entity {{
                        entity_id: '{entity_id}',
                        knowledge_base_id: '{knowledge_base_id}'
                      }})
                      return entity.entity_id
                    $$) as (entity_id agtype)
                    """
                ).fetchone()
            for relationship in projection.relationships:
                relationship_id = str(relationship.id)
                source_id = str(relationship.source_entity_id)
                target_id = str(relationship.target_entity_id)
                row = connection.execute(
                    f"""
                    select * from cypher('{self._graph_name}', $$
                      match (source:Entity {{entity_id: '{source_id}'}}),
                            (target:Entity {{entity_id: '{target_id}'}})
                      merge (source)-[relationship:RELATED {{
                        relationship_id: '{relationship_id}',
                        knowledge_base_id: '{knowledge_base_id}'
                      }}]->(target)
                      return relationship.relationship_id
                    $$) as (relationship_id agtype)
                    """
                ).fetchone()
                if row is None:
                    raise RuntimeError("AGE relationship projection failed")

    def traverse(
        self,
        *,
        knowledge_base_id: UUID,
        seed_entity_ids: tuple[UUID, ...],
        max_hops: int,
        limit: int,
    ) -> tuple[UUID, ...]:
        if not seed_entity_ids:
            return ()
        if max_hops not in (1, 2) or limit < 1 or limit > 50:
            raise ValueError("AGE traversal budget is invalid")
        kb = str(knowledge_base_id)
        seeds = ", ".join(f"'{seed}'" for seed in seed_entity_ids)
        found: list[UUID] = []
        with psycopg.connect(self._database_url) as connection:
            self._prepare(connection)
            one_hop = connection.execute(
                f"""
                select relationship_id::text
                from cypher('{self._graph_name}', $$
                  match (seed:Entity)-[relationship:RELATED]-(neighbor:Entity)
                  where seed.knowledge_base_id = '{kb}'
                    and neighbor.knowledge_base_id = '{kb}'
                    and relationship.knowledge_base_id = '{kb}'
                    and seed.entity_id in [{seeds}]
                  return distinct relationship.relationship_id
                  limit {limit}
                $$) as (relationship_id agtype)
                """
            ).fetchall()
            for row in one_hop:
                candidate = _agtype_uuid(row[0])
                if candidate not in found:
                    found.append(candidate)
            if max_hops == 2 and len(found) < limit:
                two_hop = connection.execute(
                    f"""
                    select first_id::text, second_id::text
                    from cypher('{self._graph_name}', $$
                      match (seed:Entity)-[first:RELATED]-(middle:Entity)
                            -[second:RELATED]-(neighbor:Entity)
                      where seed.knowledge_base_id = '{kb}'
                        and middle.knowledge_base_id = '{kb}'
                        and neighbor.knowledge_base_id = '{kb}'
                        and first.knowledge_base_id = '{kb}'
                        and second.knowledge_base_id = '{kb}'
                        and seed.entity_id in [{seeds}]
                      return distinct first.relationship_id, second.relationship_id
                      limit {limit}
                    $$) as (first_id agtype, second_id agtype)
                    """
                ).fetchall()
                for row in two_hop:
                    for value in row:
                        candidate = _agtype_uuid(value)
                        if candidate not in found:
                            found.append(candidate)
                            if len(found) == limit:
                                break
                    if len(found) == limit:
                        break
        return tuple(found)
