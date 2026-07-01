"""P1 Router — Domain Logic.

Intent classification engine using Naive Bayes, keyword matching,
and rule-based heuristics. Designed for <100ms classification latency.

In production, this can be swapped for a transformer-based model
(e.g., BERT fine-tuned on intent classification) without changing
the interface.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Any
from collections import defaultdict

import structlog
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
import numpy as np

from p1_router.core.config import get_settings
from p1_router.domain.router_models import ClassificationResult, PersonaProfile

logger = structlog.get_logger()


class IntentClassifier:
    """Intent classifier with multiple strategies.

    Strategies (in order of priority):
        1. Exact match: persona-specific command patterns
        2. Keyword match: weighted keyword scoring
        3. Naive Bayes: TF-IDF + MultinomialNB
        4. Fallback: default to G1 Arbiter

    Args:
        model: Classification model type (naive_bayes, keyword, ensemble).
    """

    # Persona keyword dictionaries for keyword-based classification
    PERSONA_KEYWORDS: Dict[str, List[str]] = {
        "p1": ["route", "direct", "send", "where", "which", "who should"],
        "p2": ["audit", "log", "record", "ledger", "track", "history", "evidence"],
        "p3": ["verify", "check", "validate", "hallucination", "false", "claim", "trust"],
        "g1": ["compliance", "certify", "approve", "veto", "binding", "decision", "authority"],
        "g2": ["penetration", "attack", "red team", "exploit", "threat", "offensive"],
        "g3": ["synthesize", "research", "pattern", "insight", "cross-domain", "analysis"],
        "g4": ["forecast", "trend", "market", "future", "strategy", "competitive"],
        "g5": ["timeline", "history", "when", "causal", "chronicle", "release date"],
        "g6": ["data governance", "pii", "privacy", "gdpr", "sensitivity", "data protection"],
        "g7": ["mesh", "coordinate", "federation", "api", "integration", "topology"],
        "d1": ["quality", "six sigma", "spc", "control chart", "defect", "measurement"],
        "d2": ["security", "vulnerability", "scan", "sbom", "zero trust", "defensive"],
        "d3": ["project", "delivery", "release", "plan", "milestone", "raci", "orchestration"],
        "d4": ["knowledge", "rag", "search", "semantic", "graph", "curate", "information"],
        "d5": ["incident", "sre", "observability", "monitoring", "alert", "capacity"],
        "d6": ["model", "drift", "bias", "a/b test", "performance", "guardian"],
        "d7": ["test", "evidence", "automation", "regression", "traceability", "compliance test"],
        "d8": ["document", "diagram", "c4", "api doc", "briefing", "architecture doc"],
        "d9": ["code", "generate", "tdd", "programming", "sdk", "forward engineer", "develop"],
    }

    # Persona profiles with capabilities and SLOs
    PERSONA_PROFILES: Dict[str, PersonaProfile] = {
        "p1": PersonaProfile(
            id="p1", name="Router", tier="platform",
            skills=["intent_classification", "persona_selection"],
            slo_latency_ms=100, confidence_weight=0.5,
        ),
        "p2": PersonaProfile(
            id="p2", name="Ledger Keeper", tier="platform",
            skills=["audit_trails", "hash_chains"],
            slo_latency_ms=100, confidence_weight=0.5,
        ),
        "p3": PersonaProfile(
            id="p3", name="Hallucination Guard", tier="platform",
            skills=["claim_verification", "evidence_binding"],
            slo_latency_ms=200, confidence_weight=0.5,
        ),
        "g1": PersonaProfile(
            id="g1", name="Arbiter", tier="governance",
            skills=["compliance_certification", "binding_decisions"],
            slo_latency_ms=500, confidence_weight=1.0,
        ),
        "g2": PersonaProfile(
            id="g2", name="Red Team", tier="governance",
            skills=["penetration_testing", "attack_simulation"],
            slo_latency_ms=2000, confidence_weight=1.0,
        ),
        "g3": PersonaProfile(
            id="g3", name="Synthesist", tier="governance",
            skills=["multi_agent_research", "pattern_detection"],
            slo_latency_ms=3000, confidence_weight=1.0,
        ),
        "g4": PersonaProfile(
            id="g4", name="Futurist", tier="governance",
            skills=["market_forecasting", "trend_analysis"],
            slo_latency_ms=2000, confidence_weight=1.0,
        ),
        "g5": PersonaProfile(
            id="g5", name="Chronicler", tier="governance",
            skills=["timeline_analysis", "causal_linking"],
            slo_latency_ms=2000, confidence_weight=1.0,
        ),
        "g6": PersonaProfile(
            id="g6", name="Sentinel", tier="governance",
            skills=["data_governance", "pii_detection"],
            slo_latency_ms=1000, confidence_weight=1.0,
        ),
        "g7": PersonaProfile(
            id="g7", name="Mesh Weaver", tier="governance",
            skills=["cross_system_coordination", "api_federation"],
            slo_latency_ms=1000, confidence_weight=1.0,
        ),
        "d1": PersonaProfile(
            id="d1", name="Quality Engineer", tier="domain",
            skills=["six_sigma", "spc", "test_strategy"],
            slo_latency_ms=2000, confidence_weight=1.0,
        ),
        "d2": PersonaProfile(
            id="d2", name="Security Architect", tier="domain",
            skills=["defensive_security", "sbom", "zero_trust"],
            slo_latency_ms=2000, confidence_weight=1.0,
        ),
        "d3": PersonaProfile(
            id="d3", name="Delivery Captain", tier="domain",
            skills=["project_orchestration", "release_planning"],
            slo_latency_ms=1000, confidence_weight=1.0,
        ),
        "d4": PersonaProfile(
            id="d4", name="Knowledge Curator", tier="domain",
            skills=["rag", "semantic_search", "knowledge_graphs"],
            slo_latency_ms=2000, confidence_weight=1.0,
        ),
        "d5": PersonaProfile(
            id="d5", name="SRE Commander", tier="domain",
            skills=["incident_response", "observability", "capacity_planning"],
            slo_latency_ms=500, confidence_weight=1.0,
        ),
        "d6": PersonaProfile(
            id="d6", name="Model Guardian", tier="domain",
            skills=["drift_detection", "bias_audit", "model_monitoring"],
            slo_latency_ms=3000, confidence_weight=1.0,
        ),
        "d7": PersonaProfile(
            id="d7", name="Test Automator", tier="domain",
            skills=["evidence_automation", "visual_regression"],
            slo_latency_ms=10000, confidence_weight=1.0,
        ),
        "d8": PersonaProfile(
            id="d8", name="Doc Architect", tier="domain",
            skills=["c4_diagrams", "api_docs", "executive_briefings"],
            slo_latency_ms=5000, confidence_weight=1.0,
        ),
        "d9": PersonaProfile(
            id="d9", name="Forward Engineer", tier="domain",
            skills=["code_generation", "tdd", "api_design"],
            slo_latency_ms=5000, confidence_weight=1.0,
        ),
    }

    # Exact match patterns (regex)
    EXACT_PATTERNS: Dict[str, List[str]] = {
        "p2": [r"^\s*(log|audit|record)\s+(this|that|it)\s*$"],
        "p3": [r"^\s*(verify|check|validate)\s+(this|that|it)\s*$"],
        "g1": [r"^\s*(is this|are we)\s+(compliant|approved|certified)\s*\??\s*$"],
        "d2": [r"^\s*(scan|security check|vulnerability scan)\s*$"],
        "d9": [r"^\s*(write|generate|create)\s+(code|function|class|api)\s*$"],
    }

    def __init__(self, model: str = "naive_bayes") -> None:
        """Initialize classifier.

        Args:
            model: Model type (naive_bayes, keyword, ensemble).
        """
        self.model_type = model
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._classifier: Optional[MultinomialNB] = None
        self._is_trained = False
        self._persona_ids = list(self.PERSONA_PROFILES.keys())

    async def load(self) -> None:
        """Load/initialize the classification model."""
        if self.model_type in ("naive_bayes", "ensemble"):
            await self._train_naive_bayes()
        logger.info("classifier.initialized", model=self.model_type)

    async def _train_naive_bayes(self) -> None:
        """Train Naive Bayes on synthetic training data."""
        # Generate synthetic training examples from keywords
        texts = []
        labels = []
        for persona_id, keywords in self.PERSONA_KEYWORDS.items():
            for keyword in keywords:
                texts.append(keyword)
                labels.append(persona_id)
                # Add variations
                texts.append(f"how to {keyword}")
                labels.append(persona_id)
                texts.append(f"help me {keyword}")
                labels.append(persona_id)
                texts.append(f"I need {keyword}")
                labels.append(persona_id)

        self._vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            max_features=500,
            ngram_range=(1, 2),
        )
        X = self._vectorizer.fit_transform(texts)
        self._classifier = MultinomialNB(alpha=0.1)
        self._classifier.fit(X, labels)
        self._is_trained = True
        logger.info(
            "naive_bayes.trained",
            samples=len(texts),
            classes=len(set(labels)),
        )

    async def classify(
        self,
        request: str,
        context: Dict[str, Any],
        required_persona: Optional[str] = None,
    ) -> ClassificationResult:
        """Classify intent and select optimal persona.

        Args:
            request: User's natural language request.
            context: Conversation context.
            required_persona: Force specific persona if provided.

        Returns:
            Classification result with target persona and confidence.
        """
        settings = get_settings()
        request_lower = request.lower().strip()

        # 1. Exact match patterns
        for persona_id, patterns in self.EXACT_PATTERNS.items():
            for pattern in patterns:
                if re.match(pattern, request_lower):
                    return ClassificationResult(
                        target_persona=persona_id,
                        confidence=1.0,
                        rationale=f"Exact pattern match for {persona_id}",
                        suggested_personas=[],
                        estimated_latency_ms=self.PERSONA_PROFILES[persona_id].slo_latency_ms,
                        fallback_reason=None,
                    )

        # 2. Forced persona override
        if required_persona and required_persona in self.PERSONA_PROFILES:
            return ClassificationResult(
                target_persona=required_persona,
                confidence=1.0,
                rationale=f"Forced routing to {required_persona}",
                suggested_personas=[],
                estimated_latency_ms=self.PERSONA_PROFILES[required_persona].slo_latency_ms,
                fallback_reason=None,
            )

        # 3. Keyword-based scoring
        keyword_scores = self._keyword_classify(request_lower)

        # 4. Naive Bayes (if available)
        nb_scores: Dict[str, float] = {}
        if self.model_type in ("naive_bayes", "ensemble") and self._is_trained:
            nb_scores = self._naive_bayes_classify(request_lower)

        # 5. Ensemble scoring (weighted average)
        if self.model_type == "ensemble":
            final_scores = self._ensemble_scores(keyword_scores, nb_scores)
        else:
            final_scores = keyword_scores if keyword_scores else nb_scores

        # 6. Select top persona
        if not final_scores:
            return self._fallback_result(settings, "no classification match")

        sorted_personas = sorted(
            final_scores.items(),
            key=lambda x: x[1],
            reverse=True,
        )
        top_persona, top_score = sorted_personas[0]
        suggested = [p for p, s in sorted_personas[1:4] if s > 0.1]

        # Check confidence threshold
        if top_score < settings.confidence_threshold:
            return self._fallback_result(settings, f"confidence {top_score:.2f} below threshold {settings.confidence_threshold}")

        return ClassificationResult(
            target_persona=top_persona,
            confidence=round(top_score, 4),
            rationale=f"Keyword match + NB ensemble: top score {top_score:.2f} for {top_persona}",
            suggested_personas=suggested,
            estimated_latency_ms=self.PERSONA_PROFILES[top_persona].slo_latency_ms,
            fallback_reason=None,
        )

    def _keyword_classify(self, request: str) -> Dict[str, float]:
        """Classify using keyword matching.

        Args:
            request: Lowercase request text.

        Returns:
            Dictionary of persona_id -> score.
        """
        scores = defaultdict(float)
        for persona_id, keywords in self.PERSONA_KEYWORDS.items():
            for keyword in keywords:
                if keyword in request:
                    # Weight by keyword length (longer = more specific)
                    weight = len(keyword) / 10.0
                    scores[persona_id] += weight

        # Normalize to 0-1
        max_score = max(scores.values()) if scores else 0
        if max_score > 0:
            scores = {k: min(v / max_score, 1.0) for k, v in scores.items()}
        return dict(scores)

    def _naive_bayes_classify(self, request: str) -> Dict[str, float]:
        """Classify using Naive Bayes.

        Args:
            request: Lowercase request text.

        Returns:
            Dictionary of persona_id -> probability.
        """
        if not self._is_trained or self._vectorizer is None or self._classifier is None:
            return {}

        X = self._vectorizer.transform([request])
        probs = self._classifier.predict_proba(X)[0]
        classes = self._classifier.classes_
        return {cls: float(prob) for cls, prob in zip(classes, probs)}

    def _ensemble_scores(
        self,
        keyword_scores: Dict[str, float],
        nb_scores: Dict[str, float],
    ) -> Dict[str, float]:
        """Combine keyword and NB scores with weighted average.

        Weights: keyword 0.3, NB 0.7 (NB is more reliable when trained).
        """
        all_personas = set(keyword_scores.keys()) | set(nb_scores.keys())
        ensemble = {}
        for persona in all_personas:
            k_score = keyword_scores.get(persona, 0.0)
            nb_score = nb_scores.get(persona, 0.0)
            ensemble[persona] = 0.3 * k_score + 0.7 * nb_score
        return ensemble

    def _fallback_result(
        self,
        settings,
        reason: str,
    ) -> ClassificationResult:
        """Generate fallback routing result.

        Args:
            settings: Application settings.
            reason: Why fallback was triggered.

        Returns:
            Fallback classification result.
        """
        fallback = settings.fallback_persona
        return ClassificationResult(
            target_persona=fallback,
            confidence=0.0,
            rationale=f"Fallback to {fallback}: {reason}",
            suggested_personas=["g1", "d3", "p3"],
            estimated_latency_ms=self.PERSONA_PROFILES[fallback].slo_latency_ms if fallback in self.PERSONA_PROFILES else 500,
            fallback_reason=reason,
        )
