from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

# Set up the SDK
provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)

tracer = trace.get_tracer("my-app")

# Create spans manually
with tracer.start_as_current_span("process-order") as span:
    span.set_attribute("order.id", "12345")
    with tracer.start_as_current_span("charge-card"):
        pass  # nested span — your payment logic here