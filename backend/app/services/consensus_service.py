"""Multi-model consensus service for SGP generation."""

import asyncio
import logging
import re
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict, Counter
from dataclasses import dataclass

from app.llm.groq_provider import GroqProvider
from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class ParsedLeg:
    """Normalized parlay leg for comparison."""
    player: str
    market: str
    side: str
    line: float
    
    def to_key(self) -> str:
        """Create unique key for comparison."""
        return f"{self.player.lower()}|{self.market.lower()}|{self.side.lower()}|{self.line}"
    
    def to_fuzzy_key(self) -> str:
        """Create key for fuzzy comparison (excludes line)."""
        return f"{self.player.lower()}|{self.market.lower()}|{self.side.lower()}"


@dataclass
class ParsedSGP:
    """Parsed SGP from model response."""
    name: str
    legs: List[ParsedLeg]
    reasoning: str
    risk_level: str


@dataclass
class ConsensusSGP:
    """SGP with consensus metadata."""
    sgp: ParsedSGP
    vote_count: int
    models_agreed: List[str]
    confidence: float


class ConsensusService:
    """Service for multi-model consensus SGP generation."""
    
    def __init__(self):
        self.settings = get_settings()
        self.groq = GroqProvider()
    
    def normalize_player_name(self, name: str) -> str:
        """Normalize player names for comparison."""
        # Remove extra whitespace
        name = " ".join(name.split())
        # Remove common prefixes from parsing errors
        name = re.sub(r'^\d+\)[\s\-]*', '', name)
        # Remove Jr., Sr., III, etc.
        name = re.sub(r'\s+(Jr\.?|Sr\.?|III|II|IV)$', '', name, flags=re.IGNORECASE)
        return name.strip()
    
    def normalize_market(self, market: str) -> str:
        """Normalize market names for comparison."""
        # Remove extra whitespace and convert to lowercase
        market = " ".join(market.split()).lower()
        return market.strip()
    
    def get_safer_line(self, side: str, lines: List[float]) -> float:
        """Get the safer (more likely to hit) line from multiple suggestions.
        
        For OVER bets: lower line is safer (easier to exceed)
        For UNDER bets: higher line is safer (easier to stay under)
        """
        if side.lower() == "over":
            return min(lines)  # Lower line is easier to go over
        else:
            return max(lines)  # Higher line is easier to stay under
    
    def parse_sgp_response(self, response: str, model_name: str) -> List[ParsedSGP]:
        """Parse SGP suggestions from model response."""
        sgps = []
        
        # Strip DeepSeek-R1 thinking blocks
        response = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL)
        
        # Find all SGP blocks
        sgp_pattern = r'---SGP_START---\s*(.*?)\s*---SGP_END---'
        matches = re.finditer(sgp_pattern, response, re.DOTALL)
        
        for match in matches:
            sgp_text = match.group(1)
            
            try:
                # Extract name
                name_match = re.search(r'Name:\s*(.+?)(?:\n|$)', sgp_text)
                name = name_match.group(1).strip() if name_match else f"SGP from {model_name}"
                
                # Extract risk level
                risk_match = re.search(r'Risk Level:\s*(.+?)(?:\n|$)', sgp_text, re.IGNORECASE)
                risk_level = risk_match.group(1).strip() if risk_match else "moderate"
                
                # Extract legs
                legs = []
                leg_section = re.search(r'Legs:\s*\n(.*?)(?=Reasoning:|$)', sgp_text, re.DOTALL)
                if leg_section:
                    leg_lines = leg_section.group(1).strip().split('\n')
                    for line in leg_lines:
                        line = line.strip()
                        if not line or not line.startswith('-'):
                            continue
                        
                        # Parse: - Player | Market | Over/Under | Line
                        parts = [p.strip() for p in line[1:].split('|')]
                        if len(parts) >= 4:
                            player = self.normalize_player_name(parts[0])
                            market = self.normalize_market(parts[1])
                            side = parts[2].lower().strip()
                            try:
                                # Extract just the numeric line value (handles "206.5 (-112)" format)
                                line_str = parts[3].strip()
                                # Remove any odds notation like "(-112)" or "(+101)"
                                line_str = re.sub(r'\s*\([+-]?\d+\)\s*', '', line_str)
                                line_value = float(line_str)
                                legs.append(ParsedLeg(player, market, side, line_value))
                            except (ValueError, IndexError) as e:
                                logger.warning(f"Failed to parse leg line value: {parts[3]} - {e}")
                                continue
                
                # Extract reasoning
                reasoning_match = re.search(r'Reasoning:\s*(.+?)(?=---SGP|$)', sgp_text, re.DOTALL)
                reasoning = reasoning_match.group(1).strip() if reasoning_match else ""
                
                if legs:  # Only add if we successfully parsed legs
                    sgps.append(ParsedSGP(name, legs, reasoning, risk_level))
                else:
                    logger.warning(f"No valid legs found in SGP from {model_name}")
                    
            except Exception as e:
                logger.error(f"Error parsing SGP from {model_name}: {e}")
                continue
        
        return sgps
    
    async def query_model(
        self,
        model_name: str,
        system_prompt: str,
        user_prompt: str,
        timeout: int
    ) -> Tuple[str, Optional[str]]:
        """Query a single model with timeout."""
        try:
            # Create a new GroqProvider instance with the specific model
            groq_client = GroqProvider(model=model_name)
            response = await asyncio.wait_for(
                groq_client.generate(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    temperature=0.7
                ),
                timeout=timeout
            )
            logger.info(f"✓ Model {model_name} responded successfully")
            return model_name, response.content
        except asyncio.TimeoutError:
            logger.warning(f"✗ Model {model_name} timed out after {timeout}s")
            return model_name, None
        except Exception as e:
            logger.error(f"✗ Model {model_name} failed: {e}")
            return model_name, None
    
    def find_consensus_sgps(
        self,
        all_sgps: Dict[str, List[ParsedSGP]],
        threshold: int
    ) -> List[ConsensusSGP]:
        """Find SGPs that appear across multiple models using fuzzy leg matching."""
        # Step 1: Collect all unique legs with their fuzzy keys
        fuzzy_leg_groups: Dict[str, List[Tuple[str, ParsedLeg]]] = defaultdict(list)
        
        for model_name, sgps in all_sgps.items():
            for sgp in sgps:
                for leg in sgp.legs:
                    fuzzy_key = leg.to_fuzzy_key()
                    fuzzy_leg_groups[fuzzy_key].append((model_name, leg))
        
        # Step 2: For each fuzzy leg group, determine the consensus leg
        consensus_legs: Dict[str, ParsedLeg] = {}
        
        for fuzzy_key, model_leg_pairs in fuzzy_leg_groups.items():
            if len(model_leg_pairs) >= threshold:
                # Extract side and lines
                side = model_leg_pairs[0][1].side  # All should have same side
                lines = [leg.line for _, leg in model_leg_pairs]
                
                # Get safer line
                safer_line = self.get_safer_line(side, lines)
                
                # Create consensus leg with safer line
                representative_leg = model_leg_pairs[0][1]
                consensus_legs[fuzzy_key] = ParsedLeg(
                    player=representative_leg.player,
                    market=representative_leg.market,
                    side=side,
                    line=safer_line
                )
                
                logger.info(f"  Fuzzy consensus leg: {fuzzy_key} -> {safer_line} ({len(model_leg_pairs)} models, lines: {lines})")
        
        # Step 3: Group SGPs by their consensus leg signatures
        leg_signatures: Dict[str, List[Tuple[str, ParsedSGP]]] = defaultdict(list)
        
        for model_name, sgps in all_sgps.items():
            for sgp in sgps:
                # Convert SGP legs to consensus legs
                consensus_sgp_legs = []
                for leg in sgp.legs:
                    fuzzy_key = leg.to_fuzzy_key()
                    if fuzzy_key in consensus_legs:
                        consensus_sgp_legs.append(consensus_legs[fuzzy_key])
                    else:
                        # Leg didn't meet threshold, skip this SGP
                        consensus_sgp_legs = []
                        break
                
                if consensus_sgp_legs:
                    # Create signature from sorted consensus leg keys
                    leg_keys = sorted([leg.to_key() for leg in consensus_sgp_legs])
                    signature = "||".join(leg_keys)
                    leg_signatures[signature].append((model_name, sgp))
        
        # Step 4: Find signatures that meet threshold
        consensus_sgps = []
        for signature, model_sgp_pairs in leg_signatures.items():
            vote_count = len(model_sgp_pairs)
            
            if vote_count >= threshold:
                models_agreed = [model for model, _ in model_sgp_pairs]
                # Use the first SGP (could also do majority vote on name/reasoning)
                representative_sgp = model_sgp_pairs[0][1]
                confidence = vote_count / len(self.settings.consensus_models)
                
                consensus_sgps.append(ConsensusSGP(
                    sgp=representative_sgp,
                    vote_count=vote_count,
                    models_agreed=models_agreed,
                    confidence=confidence
                ))
                
                logger.info(f"  ✅ Consensus SGP: {signature} ({vote_count}/{len(self.settings.consensus_models)} models)")
        
        # If no consensus found, return ALL individual model SGPs
        if not consensus_sgps:
            logger.info("  ⚠️ No consensus reached - returning all individual model SGPs")
            for model_name, sgps in all_sgps.items():
                for sgp in sgps:
                    consensus_sgps.append(ConsensusSGP(
                        sgp=sgp,
                        vote_count=1,
                        models_agreed=[model_name],
                        confidence=1.0 / len(self.settings.consensus_models)
                    ))
        
        # Sort by confidence (vote count) descending
        consensus_sgps.sort(key=lambda x: x.vote_count, reverse=True)
        
        return consensus_sgps
    
    async def generate_consensus_sgps(
        self,
        system_prompt: str,
        user_prompt: str,
        use_consensus: bool = True
    ) -> Tuple[List[ConsensusSGP], Dict[str, Any]]:
        """
        Generate SGPs using multiple models and find consensus.
        
        Args:
            system_prompt: System prompt for models
            user_prompt: User prompt with game context
            use_consensus: If False, only use single model (fast mode)
        
        Returns:
            Tuple of (consensus_sgps, metadata)
        """
        if not use_consensus:
            # Fast mode: single model
            logger.info("🚀 Fast mode: Using single model")
            model = self.settings.groq_model
            _, response = await self.query_model(
                model,
                system_prompt,
                user_prompt,
                self.settings.consensus_timeout
            )
            
            if response:
                sgps = self.parse_sgp_response(response, model)
                # Convert to ConsensusSGP format
                consensus_sgps = [
                    ConsensusSGP(sgp, 1, [model], 1.0)
                    for sgp in sgps
                ]
                metadata = {
                    "mode": "fast",
                    "models_queried": 1,
                    "models_succeeded": 1,
                    "consensus_threshold": 1
                }
                return consensus_sgps, metadata
            else:
                return [], {
                    "mode": "fast",
                    "models_queried": 1,
                    "models_succeeded": 0,
                    "error": "Single model failed"
                }
        
        # Slow mode: multi-model consensus
        logger.info(f"🐢 Consensus mode: Querying {len(self.settings.consensus_models)} models in parallel")
        
        # Query all models in parallel
        tasks = [
            self.query_model(
                model,
                system_prompt,
                user_prompt,
                self.settings.consensus_timeout
            )
            for model in self.settings.consensus_models
        ]
        
        results = await asyncio.gather(*tasks)
        
        # Parse responses
        all_sgps: Dict[str, List[ParsedSGP]] = {}
        for model_name, response in results:
            if response:
                parsed = self.parse_sgp_response(response, model_name)
                all_sgps[model_name] = parsed
                logger.info(f"  {model_name}: {len(parsed)} SGPs parsed")
            else:
                all_sgps[model_name] = []
        
        # Find consensus using fuzzy matching
        consensus_sgps = self.find_consensus_sgps(
            all_sgps,
            self.settings.consensus_threshold
        )
        
        # Calculate success metrics
        models_succeeded = sum(1 for sgps in all_sgps.values() if sgps)
        total_sgps = sum(len(sgps) for sgps in all_sgps.values())
        
        logger.info(f"✨ Found {len(consensus_sgps)} consensus SGPs (threshold: {self.settings.consensus_threshold}/{len(self.settings.consensus_models)})")
        logger.info(f"   Models succeeded: {models_succeeded}/{len(self.settings.consensus_models)}")
        logger.info(f"   Total SGPs parsed: {total_sgps}")
        
        # Warn if too few models succeeded
        if models_succeeded < self.settings.consensus_threshold:
            logger.warning(f"⚠️ Only {models_succeeded} models succeeded, below threshold of {self.settings.consensus_threshold}")
        
        metadata = {
            "mode": "consensus",
            "models_queried": len(self.settings.consensus_models),
            "models_succeeded": models_succeeded,
            "consensus_threshold": self.settings.consensus_threshold,
            "total_sgps_generated": total_sgps,
            "consensus_sgps_found": len(consensus_sgps),
            "warning": f"Only {models_succeeded} models succeeded" if models_succeeded < self.settings.consensus_threshold else None
        }
        
        return consensus_sgps, metadata


# Singleton instance
_consensus_service: Optional[ConsensusService] = None


def get_consensus_service() -> ConsensusService:
    """Get or create consensus service singleton."""
    global _consensus_service
    if _consensus_service is None:
        _consensus_service = ConsensusService()
    return _consensus_service
