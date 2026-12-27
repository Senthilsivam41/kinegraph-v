"""Private projections. Never pass the policy graph driver or policy collection here."""
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID

from neo4j import GraphDatabase
from sqlalchemy import text

from backend.core.config import settings
from backend.ingestion.leave import replay


def authorized(db, reviewer, decision):
    """Check current access, including withdrawals that have not reached either store."""
    return db.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM decision_events e JOIN leave_amendments a USING (tenant_id,revision_id)
            WHERE e.tenant_id=:tenant AND e.decision_id=:decision AND e.sequence=1
              AND a.confirmed_event_id=e.event_id
              AND (:creator OR (:maintainer AND a.maintainer_id=:actor))
              AND NOT EXISTS (SELECT 1 FROM withdrawn_decisions w
                  WHERE w.tenant_id=e.tenant_id AND w.decision_id=e.decision_id)
        )
    """), dict(tenant=reviewer.tenant_id, actor=reviewer.actor_id, creator=reviewer.creator,
               maintainer=reviewer.maintainer, decision=decision)).scalar_one()


def project(history):
    first = history[0]
    status, links = replay(history)
    edges = []

    def link(kind, ref, event, state=""):
        edges.append(dict(kind=kind, ref=str(ref), sequence=event["sequence"], state=state))

    link("APPLIED_POLICY", first["policy_id"], first, first["policy_version"])
    for ref in set(first["context_refs"]):
        link("PRECEDENT_OF" if ref in first["precedent_ids"] else "USED_CONTEXT", ref, first)
    if first["escalated"]:
        link("ESCALATED_TO", "creator", first)
    for event in history:
        if event["evidence_ref"]:
            link("USED_CONTEXT", event["evidence_ref"], event, event["action_kind"])
        if event["outcome_ref"]:
            link("RECORDED_OUTCOME", event["outcome_ref"], event, event["outcome_class"] or "recorded")
            if event["outcome_class"] == "override":
                link("OVERRODE", first["proposal_ref"], event)
    active = {ref: state for ref, state in links.items() if state in ("confirmed", "disputed")}
    for ref, state in active.items():
        latest = next(e for e in reversed(history) if e["incident_ref"] == ref)
        link("CAUSED_OUTCOME", ref, latest, state)
    metadata = dict(tenant=str(first["tenant_id"]), decision=str(first["decision_id"]),
                    revision=str(first["revision_id"]), sequence=history[-1]["sequence"], status=status)
    summary = " ".join(["Leave amendment", first["impact"] or "unknown", first["action_kind"],
                        status, *sorted(active.values()),
                        *sorted(e["outcome_class"] for e in history if e["outcome_class"])])
    return metadata, edges, summary


class DecisionGraph:
    name = "graph"

    def __init__(self, uri, user, password, *, read_only=False):
        def address(value):
            url = urlsplit(value)
            host = "localhost" if url.hostname in ("127.0.0.1", "::1") else url.hostname
            return host, url.port or 7687

        if address(uri) == address(settings.NEO4J_URI):
            raise ValueError("Decision history requires a dedicated Neo4j instance")
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        if read_only:
            return
        try:
            self.driver.execute_query("""CREATE CONSTRAINT private_decision IF NOT EXISTS
                FOR (d:PrivateDecision) REQUIRE (d.tenant,d.decision) IS UNIQUE""")
        except Exception:
            self.driver.close()
            raise

    def clear(self, tenant):
        self.driver.execute_query("""MATCH (n {tenant:$tenant})
            WHERE n:PrivateDecision OR n:DecisionReference DETACH DELETE n""", tenant=tenant)

    def replace(self, tenant, decision, history):
        with self.driver.session() as session:
            session.execute_write(self._write, tenant, str(decision), history)

    @staticmethod
    def _write(tx, tenant, decision, history):
        key = dict(tenant=tenant, decision=decision)
        tx.run("""MATCH (r:DecisionReference {tenant:$tenant,decision:$decision})
                  DETACH DELETE r""", key).consume()
        if not history:
            tx.run("MATCH (d:PrivateDecision {tenant:$tenant,decision:$decision}) DETACH DELETE d", key).consume()
            return
        meta, edges, _ = project(history)
        tx.run("""MERGE (d:PrivateDecision {tenant:$tenant,decision:$decision})
                  SET d = $meta""", **key, meta=meta).consume()
        for kind in {edge["kind"] for edge in edges}:
            # Relationship names come only from the fixed vocabulary in project().
            source, dest = ("r", "d") if kind == "PRECEDENT_OF" else ("d", "r")
            tx.run(f"""MATCH (d:PrivateDecision {{tenant:$tenant,decision:$decision}})
                UNWIND $edges AS e
                CREATE (r:DecisionReference {{tenant:$tenant,decision:$decision,ref:e.ref}})
                CREATE ({source})-[:{kind} {{sequence:e.sequence,state:e.state}}]->({dest})""",
                   **key, edges=[e for e in edges if e["kind"] == kind]).consume()

    def evidence(self, db, reviewer, decision):
        if not authorized(db, reviewer, decision):
            return []
        rows, _, _ = self.driver.execute_query("""
            MATCH (d:PrivateDecision {tenant:$tenant,decision:$decision})-[e]-
                  (r:DecisionReference {tenant:$tenant,decision:$decision})
            RETURN d.status AS status,d.revision AS revision,d.sequence AS applied,
                   type(e) AS kind,r.ref AS ref,e.state AS state,e.sequence AS sequence
            ORDER BY sequence,kind,ref""", routing_="r", tenant=reviewer.tenant_id, decision=str(decision))
        return [row.data() for row in rows if row["kind"] != "PRECEDENT_OF"
                or authorized(db, reviewer, UUID(row["ref"]))]


class DecisionVectors:
    name = "vector"

    def __init__(self, client, embed):
        self.client = client
        self.embed = embed

    def _collection(self, tenant):
        name = "decisions-" + sha256(tenant.encode()).hexdigest()[:48]
        if name == settings.CHROMA_COLLECTION_NAME:
            raise ValueError("Decision and policy collections must be separate")
        return self.client.get_or_create_collection(name=name, embedding_function=None)

    def clear(self, tenant):
        self._collection(tenant).delete(where={"tenant": tenant})

    def replace(self, tenant, decision, history):
        collection = self._collection(tenant)
        if not history:
            collection.delete(ids=[str(decision)])
            return
        meta, _, summary = project(history)
        collection.upsert(ids=[str(decision)], embeddings=[self.embed(summary)],
                          documents=[summary], metadatas=[meta])

    def search(self, db, reviewer, query, limit=10):
        result = self._collection(reviewer.tenant_id).query(
            query_embeddings=[self.embed(query)], where={"tenant": reviewer.tenant_id},
            n_results=limit, include=["metadatas"])
        return [m for m in result["metadatas"][0] if m["tenant"] == reviewer.tenant_id
                and authorized(db, reviewer, UUID(m["decision"]))]
