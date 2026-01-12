"""
Clean, usable name generation helper. Supports:
 - local Hugging Face causal models (transformers pipeline)
 - Qwen/Qwen2.5-1.5B-Instruct by default with 4-bit quantization for efficiency
 - optional OpenAI via LangChain (if OPENAI_API_KEY is set)
 - optional Pinecone upsert for storing generated names
Best-practices: small, testable methods, env-config, device handling, prompt template + examples.
"""
from typing import Optional, List, Dict
import os
import logging
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Optional heavy deps imported lazily to avoid import overhead during simple use
def _import_transformers():
    from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline, BitsAndBytesConfig
    return AutoModelForCausalLM, AutoTokenizer, pipeline, BitsAndBytesConfig

def _import_langchain_openai():
    from langchain.llms import OpenAI
    return OpenAI

def _import_pinecone():
    import pinecone
    return pinecone

class NameGenerator:
    """
    Generate baby/business/character names given two seed names and gender/context.
    Uses Qwen/Qwen2.5-1.5B-Instruct by default with 4-bit quantization for efficiency.

    Usage:
      ng = NameGenerator(backend='local')  # Uses Qwen with quantization by default
      ng.generate('Ava', 'Noah', 'female')

      # Or disable quantization (uses more memory):
      ng = NameGenerator(backend='local', use_quantization=False)
    """
    def __init__(
        self,
        backend: str = "local",                 # 'local' or 'openai'
        model_name: str = "Qwen/Qwen2.5-1.5B-Instruct",  # HF model when backend='local'
        prompt_template: Optional[str] = None,
        examples: Optional[List[Dict[str, str]]] = None,
        pinecone_index: Optional[str] = None,
        use_quantization: bool = True,          # Use 4-bit quantization for efficiency
    ):
        self.backend = backend
        self.model_name = model_name
        self.examples = examples or []
        self.pinecone_index = pinecone_index
        self.use_quantization = use_quantization

        # Default prompt template optimized for instruction-tuned models (can be overridden)
        self.prompt_template = prompt_template or (
            "You are a creative name generator. Generate a single creative name by blending these two names.\n\n"
            "Name 1: {name1}\n"
            "Name 2: {name2}\n"
            "Gender/Context: {gender}\n\n"
            "Generate only one creative name (1-2 words). Output only the name, nothing else."
        )

        # Initialize backend-specific clients lazily
        self._hf_pipeline = None
        self._hf_tokenizer = None
        self._openai = None
        self._pinecone_index = None

        if self.pinecone_index:
            pinecone_api_key = os.environ.get("PINECONE_API_KEY")
            pinecone_env = os.environ.get("PINECONE_ENVIRONMENT", None)
            if not pinecone_api_key:
                logger.warning("PINECONE_API_KEY not found in env; pinecone disabled.")
                self.pinecone_index = None
            else:
                pinecone = _import_pinecone()
                pinecone.init(api_key=pinecone_api_key, environment=pinecone_env)
                self._pinecone_index = pinecone.Index(self.pinecone_index)

    def _make_prompt(self, name1: str, name2: str, gender: str) -> str:
        # Add few-shot examples if provided (keeps them short)
        examples_text = ""
        for ex in self.examples:
            examples_text += f"Name A: {ex.get('name1')}\nName B: {ex.get('name2')}\nGender/Context: {ex.get('gender')}\nOutput: {ex.get('output')}\n\n"
        return examples_text + self.prompt_template.format(name1=name1, name2=name2, gender=gender)

    def _ensure_local_pipeline(self):
        if self._hf_pipeline is not None:
            return

        import torch
        AutoModelForCausalLM, AutoTokenizer, pipeline, BitsAndBytesConfig = _import_transformers()

        # Load tokenizer
        tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        # Ensure tokenizer has a pad token for batching/generation
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token or "<|endoftext|>"

        # Configure quantization if enabled
        model_kwargs = {}
        if self.use_quantization and torch.cuda.is_available():
            logger.info("Loading model with 4-bit quantization (GPU)")
            quantization_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_use_double_quant=True,
                bnb_4bit_quant_type="nf4"
            )
            model_kwargs["quantization_config"] = quantization_config
            model_kwargs["device_map"] = "auto"
        elif self.use_quantization:
            logger.warning("Quantization requested but CUDA not available, loading without quantization")

        # Load model
        model = AutoModelForCausalLM.from_pretrained(self.model_name, **model_kwargs)

        # Determine device for pipeline (quantized models handle device internally)
        device = None if "device_map" in model_kwargs else (0 if torch.cuda.is_available() else -1)

        self._hf_tokenizer = tokenizer
        self._hf_pipeline = pipeline("text-generation", model=model, tokenizer=tokenizer, device=device)

    def _ensure_openai_client(self):
        if self._openai is not None:
            return
        OpenAI = _import_langchain_openai()
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment for openai backend.")
        # LangChain OpenAI will read OPENAI_API_KEY from env automatically
        self._openai = OpenAI(temperature=0.9, max_tokens=30)

    def generate(
        self,
        name1: str,
        name2: str,
        gender: str,
        temperature: float = 0.9,
        max_new_tokens: int = 20,
        num_return_sequences: int = 1,
    ) -> List[str]:
        """
        Generate one or more candidate names.
        Returns list of generated strings (cleaned).
        """
        prompt = self._make_prompt(name1, name2, gender)

        if self.backend == "local":
            self._ensure_local_pipeline()
            gen = self._hf_pipeline(
                prompt,
                do_sample=True,
                temperature=temperature,
                max_new_tokens=max_new_tokens,
                num_return_sequences=num_return_sequences,
                pad_token_id=self._hf_tokenizer.pad_token_id,
                eos_token_id=self._hf_tokenizer.eos_token_id,
            )
            outputs = [self._postprocess_output(item["generated_text"], prompt) for item in gen]
        elif self.backend == "openai":
            self._ensure_openai_client()
            outputs = []
            for _ in range(num_return_sequences):
                out = self._openai(prompt)
                outputs.append(self._postprocess_output(out, prompt))
        else:
            raise ValueError("backend must be 'local' or 'openai'")

        # Optionally persist to Pinecone (store the prompt+name as metadata)
        if self._pinecone_index:
            for i, name in enumerate(outputs):
                try:
                    # Simple embedding: use tokenizer ids mean as a placeholder or integrate an embedding model
                    # TODO: replace with a proper embedding model (OpenAI embeddings or HuggingFace sentence-transformers)
                    vector = [float(ord(c) % 256) for c in (name[:128])]  # placeholder, not recommended for production
                    meta = {"name": name, "name1": name1, "name2": name2, "gender": gender}
                    self._pinecone_index.upsert([(f"{name1}-{name2}-{i}", vector, meta)])
                except Exception as e:
                    logger.debug("Pinecone upsert failed: %s", e)

        return outputs

    @staticmethod
    def _postprocess_output(generated_text: str, prompt: str) -> str:
        # Remove the prompt prefix and extract first line / first reasonable token group
        try:
            text = generated_text[len(prompt):].strip()
        except Exception:
            text = generated_text.strip()
        # Keep only the first line / sentence and remove surrounding punctuation
        first_line = text.splitlines()[0].strip()
        # Remove trailing punctuation that is not part of normal names
        return first_line.strip(" \n\"'.,;:()[]{}")

# A small utility for training a simple classifier (kept separate from generation logic)
def train_bert_classifier(dataset, model_name="bert-base-uncased", epochs=3, batch_size=16):
    """
    Train a BERT classification model from a dataset of (text, label) tuples.
    This is a convenience wrapper — ensure dataset is prepared externally.
    """
    from transformers import BertTokenizer, BertForSequenceClassification, AdamW, get_linear_schedule_with_warmup
    import torch
    from torch.utils.data import TensorDataset, random_split, DataLoader, RandomSampler, SequentialSampler

    tokenizer = BertTokenizer.from_pretrained(model_name)
    model = BertForSequenceClassification.from_pretrained(model_name, num_labels=2)

    input_ids, attention_masks, labels = [], [], []
    for text, label in dataset:
        enc = tokenizer.encode_plus(
            text,
            add_special_tokens=True,
            max_length=128,
            truncation=True,
            padding="max_length",
            return_attention_mask=True,
            return_tensors="pt",
        )
        input_ids.append(enc["input_ids"])
        attention_masks.append(enc["attention_mask"])
        labels.append(torch.tensor(label).unsqueeze(0))

    input_ids = torch.cat(input_ids, dim=0)
    attention_masks = torch.cat(attention_masks, dim=0)
    labels = torch.cat(labels, dim=0)

    dataset = TensorDataset(input_ids, attention_masks, labels)
    train_size = int(0.8 * len(dataset))
    val_size = len(dataset) - train_size
    train_ds, val_ds = random_split(dataset, [train_size, val_size])

    train_loader = DataLoader(train_ds, sampler=RandomSampler(train_ds), batch_size=batch_size)
    val_loader = DataLoader(val_ds, sampler=SequentialSampler(val_ds), batch_size=batch_size)

    optimizer = AdamW(model.parameters(), lr=2e-5, eps=1e-8)
    total_steps = len(train_loader) * epochs
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=0, num_training_steps=total_steps)

    device = "cuda" if __import__("torch").cuda.is_available() else "cpu"
    model.to(device)

    for epoch in range(epochs):
        model.train()
        for batch in train_loader:
            b_input_ids, b_attn, b_labels = [b.to(device) for b in batch]
            model.zero_grad()
            outputs = model(b_input_ids, attention_mask=b_attn, labels=b_labels)
            loss = outputs.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()

        # Evaluation loop omitted for brevity — add accuracy/metrics as needed

    return model

# Example usage (only when executed directly)
if __name__ == "__main__":
    ng = NameGenerator(
        backend="local",
        model_name=os.environ.get("HF_NAME_MODEL", "Qwen/Qwen2.5-1.5B-Instruct"),
        use_quantization=True
    )
    print(ng.generate("Ava", "Noah", "female", num_return_sequences=3))