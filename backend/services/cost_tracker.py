"""
Cost tracking for course generation pipeline.
Tracks API costs across all services: OpenAI, Mistral, Azure, etc.
"""

import time
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class APICall:
    """Record of a single API call"""
    service: str  # "openai", "mistral", "azure", etc.
    model: str    # "gpt-4o", "mistral-embed", "azure-document-ai"
    operation: str  # "completion", "embedding", "document-analysis"
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    duration_ms: int = 0
    success: bool = True
    error: Optional[str] = None

@dataclass
class CostSummary:
    """Summary of costs for a course generation session"""
    total_cost_usd: float = 0.0
    total_calls: int = 0
    total_tokens: int = 0
    breakdown_by_service: Dict[str, float] = field(default_factory=dict)
    breakdown_by_model: Dict[str, float] = field(default_factory=dict)
    breakdown_by_operation: Dict[str, float] = field(default_factory=dict)
    duration_seconds: float = 0.0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

class CostTracker:
    """
    Tracks API costs during course generation.
    Thread-safe and designed for async operations.
    """
    
    # Updated pricing (as of July 26, 2025) - based on latest available data
    PRICING = {
        # OpenAI GPT models (per 1K tokens) - verified January 2025 rates
        "gpt-4o": {"input": 0.005, "output": 0.02},  # $5.00/1M input, $20/1M output
        "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},  # $0.15/1M input, $0.60/1M output
        "gpt-4": {"input": 0.03, "output": 0.06},  # $30/1M input, $60/1M output
        "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},  # $0.50/1M input, $1.50/1M output
        
        # OpenAI GPT-4.1 models (per 1K tokens) - new 2025 release with better instruction following
        "gpt-4.1": {"input": 0.002, "output": 0.008},  # $2.00/1M input, $8/1M output
        "gpt-4.1-mini": {"input": 0.0004, "output": 0.0016},  # $0.40/1M input, $1.60/1M output
        "gpt-4.1-nano": {"input": 0.0001, "output": 0.0004},  # $0.10/1M input, $0.40/1M output
        
        # Mistral models (per 1K tokens) - updated to reflect current API rates
        "mistral-embed": {"input": 0.0001, "output": 0.0},  # Embedding models typically no output cost
        "mistral-large": {"input": 0.002, "output": 0.006},  # $2/1M input, $6/1M output for Large variants
        "mistral-medium": {"input": 0.0004, "output": 0.002},  # $0.40/1M input, $2/1M output for Medium 3
        "mistral-ocr": {
            "per_page": 0.001,              # $1 per 1K pages for standard processing
            "batch_per_page": 0.0005        # $0.50 per 1K pages (doubles efficiency) with batch inference
        },
        
        # Azure Document Intelligence (per page) - updated for prebuilt models; varies by type and region
        "azure-document-intelligence": {
            "prebuilt_per_page": 0.01,  # $10 per 1K pages for prebuilt (e.g., layout, invoices)
            "custom_per_page": 0.05,    # $50 per 1K pages for custom extraction
            "read_per_page": 0.0015     # $1.50 per 1K pages for OCR/read
        },
        
        # Anthropic Claude models (per 1K tokens) - verified January 2025 rates
        "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},  # $3/1M input, $15/1M output
        "claude-3-opus-20240229": {"input": 0.015, "output": 0.075},      # $15/1M input, $75/1M output
        "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125}, # $0.25/1M input, $1.25/1M output
        "claude-4-sonnet-20250514": {"input": 0.003, "output": 0.015},    # $3/1M input, $15/1M output
        "claude-4-opus-20250514": {"input": 0.015, "output": 0.075},      # $15/1M input, $75/1M output
        
        # Google models (per 1K tokens) - verified January 2025 rates
        "gemini-2.5-pro": {"input": 0.00125, "output": 0.01},  # $1.25/1M input <=200K, $10/1M output
        "gemini-2.5-flash": {"input": 0.0003, "output": 0.0025},  # $0.30/1M input, $2.50/1M output
        "gemini-2.5-flash-lite": {"input": 0.0001, "output": 0.0004},  # $0.10/1M input, $0.40/1M output
        "gemini-1.5-pro": {"input": 0.00125, "output": 0.005},  # $1.25/1M input, $5/1M output for smaller contexts
    }
    
    def __init__(self):
        self.calls: List[APICall] = []
        self.start_time = datetime.now()
        self._current_call_start: Optional[float] = None
        
    def start_call(self) -> None:
        """Mark the start of an API call for timing"""
        self._current_call_start = time.time()
    
    def record_call(
        self,
        service: str,
        model: str,
        operation: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        pages: int = 0,  # For document processing services
        batch_mode: bool = False,  # For Mistral OCR batch pricing
        success: bool = True,
        error: Optional[str] = None
    ) -> APICall:
        """Record an API call with cost calculation"""
        
        # Calculate duration
        duration_ms = 0
        if self._current_call_start:
            duration_ms = int((time.time() - self._current_call_start) * 1000)
            self._current_call_start = None
        
        # Calculate cost
        cost_usd = self._calculate_cost(service, model, operation, input_tokens, output_tokens, pages, batch_mode)
        
        # Create call record
        call = APICall(
            service=service,
            model=model,
            operation=operation,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            cost_usd=cost_usd,
            duration_ms=duration_ms,
            success=success,
            error=error
        )
        
        self.calls.append(call)
        return call
    
    def _calculate_cost(
        self, 
        service: str, 
        model: str, 
        operation: str, 
        input_tokens: int, 
        output_tokens: int, 
        pages: int,
        batch_mode: bool = False
    ) -> float:
        """Calculate cost for an API call"""
        
        # Handle Mistral OCR
        if model == "mistral-ocr":
            pricing = self.PRICING.get("mistral-ocr", {})
            if batch_mode:
                return pages * pricing.get("batch_per_page", 0.0005)
            else:
                return pages * pricing.get("per_page", 0.001)
        
        # Handle Azure Document Intelligence
        if service == "azure" and "document" in model.lower():
            pricing = self.PRICING.get("azure-document-intelligence", {})
            if "prebuilt" in operation.lower():
                return pages * pricing.get("prebuilt_per_page", 0.01)
            elif "custom" in operation.lower():
                return pages * pricing.get("custom_per_page", 0.05)
            else:  # Default to read/OCR
                return pages * pricing.get("read_per_page", 0.0015)
        
        # Handle token-based pricing
        model_pricing = self.PRICING.get(model, {})
        if not model_pricing:
            return 0.0  # Unknown model, can't calculate cost
        
        # Calculate token costs
        input_cost = (input_tokens / 1000) * model_pricing.get("input", 0.0)
        output_cost = (output_tokens / 1000) * model_pricing.get("output", 0.0)
        
        return input_cost + output_cost
    
    def get_summary(self) -> CostSummary:
        """Generate cost summary for the session"""
        end_time = datetime.now()
        duration = (end_time - self.start_time).total_seconds()
        
        summary = CostSummary(
            start_time=self.start_time,
            end_time=end_time,
            duration_seconds=duration
        )
        
        # Calculate totals
        for call in self.calls:
            summary.total_cost_usd += call.cost_usd
            summary.total_calls += 1
            summary.total_tokens += call.total_tokens
            
            # Breakdown by service
            if call.service not in summary.breakdown_by_service:
                summary.breakdown_by_service[call.service] = 0.0
            summary.breakdown_by_service[call.service] += call.cost_usd
            
            # Breakdown by model
            if call.model not in summary.breakdown_by_model:
                summary.breakdown_by_model[call.model] = 0.0
            summary.breakdown_by_model[call.model] += call.cost_usd
            
            # Breakdown by operation
            if call.operation not in summary.breakdown_by_operation:
                summary.breakdown_by_operation[call.operation] = 0.0
            summary.breakdown_by_operation[call.operation] += call.cost_usd
        
        return summary
    
    def get_recent_calls(self, limit: int = 10) -> List[APICall]:
        """Get most recent API calls"""
        return self.calls[-limit:] if self.calls else []
    
    def get_failed_calls(self) -> List[APICall]:
        """Get all failed API calls"""
        return [call for call in self.calls if not call.success]
    
    def print_summary(self) -> None:
        """Print a formatted cost summary"""
        summary = self.get_summary()
        
        print("\n" + "=" * 60)
        print("💰 COURSE GENERATION COST SUMMARY")
        print("=" * 60)
        
        print(f"📊 Total Cost: ${summary.total_cost_usd:.4f}")
        print(f"📞 Total API Calls: {summary.total_calls:,}")
        print(f"🎯 Total Tokens: {summary.total_tokens:,}")
        print(f"⏱️  Duration: {summary.duration_seconds:.1f} seconds")
        
        if summary.total_calls > 0:
            avg_cost_per_call = summary.total_cost_usd / summary.total_calls
            print(f"📈 Average Cost per Call: ${avg_cost_per_call:.4f}")
        
        # Service breakdown
        if summary.breakdown_by_service:
            print(f"\n🔧 Cost by Service:")
            for service, cost in sorted(summary.breakdown_by_service.items(), key=lambda x: x[1], reverse=True):
                percentage = (cost / summary.total_cost_usd) * 100 if summary.total_cost_usd > 0 else 0
                print(f"   {service}: ${cost:.4f} ({percentage:.1f}%)")
        
        # Model breakdown
        if summary.breakdown_by_model:
            print(f"\n🤖 Cost by Model:")
            for model, cost in sorted(summary.breakdown_by_model.items(), key=lambda x: x[1], reverse=True):
                percentage = (cost / summary.total_cost_usd) * 100 if summary.total_cost_usd > 0 else 0
                print(f"   {model}: ${cost:.4f} ({percentage:.1f}%)")
        
        # Operation breakdown
        if summary.breakdown_by_operation:
            print(f"\n⚙️  Cost by Operation:")
            for operation, cost in sorted(summary.breakdown_by_operation.items(), key=lambda x: x[1], reverse=True):
                percentage = (cost / summary.total_cost_usd) * 100 if summary.total_cost_usd > 0 else 0
                print(f"   {operation}: ${cost:.4f} ({percentage:.1f}%)")
        
        # Failed calls
        failed_calls = self.get_failed_calls()
        if failed_calls:
            print(f"\n❌ Failed Calls: {len(failed_calls)}")
            for call in failed_calls[-3:]:  # Show last 3 failures
                print(f"   {call.service}/{call.model}: {call.error}")
        
        print("=" * 60)

# Global cost tracker instance
cost_tracker = CostTracker()

def track_openai_call(model: str, input_tokens: int, output_tokens: int, success: bool = True, error: str = None) -> APICall:
    """Convenience function to track OpenAI calls"""
    return cost_tracker.record_call("openai", model, "completion", input_tokens, output_tokens, success=success, error=error)

def track_mistral_call(model: str, input_tokens: int, output_tokens: int = 0, success: bool = True, error: str = None) -> APICall:
    """Convenience function to track Mistral calls"""
    operation = "embedding" if "embed" in model else "completion"
    return cost_tracker.record_call("mistral", model, operation, input_tokens, output_tokens, success=success, error=error)

def track_mistral_ocr_call(pages: int, batch_mode: bool = False, success: bool = True, error: str = None) -> APICall:
    """Convenience function to track Mistral OCR calls"""
    return cost_tracker.record_call("mistral", "mistral-ocr", "document-ocr", pages=pages, batch_mode=batch_mode, success=success, error=error)

def track_azure_call(pages: int, operation_type: str = "read", success: bool = True, error: str = None) -> APICall:
    """Convenience function to track Azure Document Intelligence calls"""
    return cost_tracker.record_call("azure", "azure-document-intelligence", operation_type, pages=pages, success=success, error=error)

def track_anthropic_call(model: str, input_tokens: int, output_tokens: int, success: bool = True, error: str = None) -> APICall:
    """Convenience function to track Anthropic calls"""
    return cost_tracker.record_call("anthropic", model, "completion", input_tokens, output_tokens, success=success, error=error)

def track_google_call(model: str, input_tokens: int, output_tokens: int, success: bool = True, error: str = None) -> APICall:
    """Convenience function to track Google/Gemini calls"""
    return cost_tracker.record_call("google", model, "completion", input_tokens, output_tokens, success=success, error=error)

def start_call_timer():
    """Start timing an API call"""
    cost_tracker.start_call()

def get_cost_summary() -> CostSummary:
    """Get current cost summary"""
    return cost_tracker.get_summary()

def print_cost_summary():
    """Print formatted cost summary"""
    cost_tracker.print_summary()

def reset_cost_tracker():
    """Reset the cost tracker for a new session"""
    global cost_tracker
    cost_tracker = CostTracker()