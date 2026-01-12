"""
Unified HuggingFace model for baby name generation.

Features:
- Production-ready inference with lazy loading (API-friendly)
- Supports local HF models (Qwen/Qwen2.5-1.5B-Instruct by default)
- Optional OpenAI backend fallback
- 4-bit quantization for efficient inference (~750MB vs 3GB)
- LoRA fine-tuning support for customization
- Pinecone vector DB integration for semantic search
- MLflow integration for experiment tracking

Architecture:
- NameGenerator: Main inference class (lazy loading, multi-backend)
- Training functions: LoRA and full fine-tuning utilities
- Model loading utilities: For API deployment
"""

from typing import Optional, List, Dict
import os
import logging
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
DEFAULT_MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"
USE_QUANTIZATION = True


# Lazy imports to avoid loading heavy dependencies at module import time
def _import_transformers():
    """Lazy import transformers to avoid cold start issues"""
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        pipeline,
        TrainingArguments,
        Trainer
    )
    return AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, pipeline, TrainingArguments, Trainer


def _import_torch():
    """Lazy import torch"""
    import torch
    return torch


def _import_datasets():
    """Lazy import datasets"""
    from datasets import load_dataset
    return load_dataset


def _import_langchain():
    """Lazy import langchain for OpenAI fallback"""
    from langchain.llms import OpenAI
    return OpenAI


def _import_pinecone():
    """Lazy import pinecone"""
    import pinecone
    return pinecone


def _import_peft():
    """Lazy import PEFT for LoRA training"""
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training, PeftModel
    return LoraConfig, get_peft_model, prepare_model_for_kbit_training, PeftModel


class NameGenerator:
    """
    Production-ready name generator with multiple backends and lazy loading.

    Supports:
    - Local HuggingFace models with optional 4-bit quantization
    - OpenAI fallback backend
    - Pinecone vector storage for generated names
    - Few-shot learning with examples
    - Custom prompt templates

    Usage:
        # Basic usage with local model (quantized)
        generator = NameGenerator(backend='local')
        names = generator.generate('Emma', 'Liam', 'female')

        # OpenAI fallback
        generator = NameGenerator(backend='openai')
        names = generator.generate('Emma', 'Liam', 'female')

        # With custom model
        generator = NameGenerator(
            backend='local',
            model_name='mistralai/Mistral-7B-Instruct-v0.2',
            use_quantization=True
        )
    """

    def __init__(
        self,
        backend: str = "local",
        model_name: str = DEFAULT_MODEL_NAME,
        prompt_template: Optional[str] = None,
        examples: Optional[List[Dict[str, str]]] = None,
        pinecone_index: Optional[str] = None,
        use_quantization: bool = USE_QUANTIZATION,
        adapter_path: Optional[str] = None,  # For loading fine-tuned LoRA adapters
    ):
        """
        Initialize NameGenerator.

        Args:
            backend: 'local' for HuggingFace or 'openai' for OpenAI API
            model_name: HuggingFace model name (ignored if backend='openai')
            prompt_template: Custom prompt template (optional)
            examples: Few-shot examples list of dicts with name1, name2, gender, output
            pinecone_index: Pinecone index name for vector storage (optional)
            use_quantization: Use 4-bit quantization for efficiency (GPU only)
            adapter_path: Path to LoRA adapters for fine-tuned models (optional)
        """
        self.backend = backend
        self.model_name = model_name
        self.examples = examples or []
        self.pinecone_index = pinecone_index
        self.use_quantization = use_quantization
        self.adapter_path = adapter_path

        # Default prompt template optimized for instruction-tuned models
        self.prompt_template = prompt_template or (
            "You are a creative name generator. Generate a single creative name by blending these two names.\n\n"
            "Name 1: {name1}\n"
            "Name 2: {name2}\n"
            "Gender/Context: {gender}\n\n"
            "Generate only one creative name (1-2 words). Output only the name, nothing else."
        )

        # Lazy-loaded components (initialized on first use)
        self._hf_pipeline = None
        self._hf_tokenizer = None
        self._hf_model = None
        self._openai = None
        self._pinecone_index = None

        # Initialize Pinecone if requested
        if self.pinecone_index:
            self._init_pinecone()

    def _init_pinecone(self):
        """Initialize Pinecone connection"""
        pinecone_api_key = os.environ.get("PINECONE_API_KEY")
        pinecone_env = os.environ.get("PINECONE_ENVIRONMENT")

        if not pinecone_api_key:
            logger.warning("PINECONE_API_KEY not found; Pinecone disabled")
            self.pinecone_index = None
            return

        try:
            pinecone = _import_pinecone()
            pinecone.init(api_key=pinecone_api_key, environment=pinecone_env)
            self._pinecone_index = pinecone.Index(self.pinecone_index)
            logger.info(f"Pinecone initialized: {self.pinecone_index}")
        except Exception as e:
            logger.warning(f"Failed to initialize Pinecone: {e}")
            self._pinecone_index = None

    def _make_prompt(self, name1: str, name2: str, gender: str) -> str:
        """
        Build prompt with optional few-shot examples.

        Args:
            name1: First parent name
            name2: Second parent name
            gender: Gender context (female/male/neutral)

        Returns:
            Formatted prompt string
        """
        # Add few-shot examples if provided
        examples_text = ""
        for ex in self.examples:
            examples_text += (
                f"Name A: {ex.get('name1')}\n"
                f"Name B: {ex.get('name2')}\n"
                f"Gender/Context: {ex.get('gender')}\n"
                f"Output: {ex.get('output')}\n\n"
            )

        return examples_text + self.prompt_template.format(
            name1=name1,
            name2=name2,
            gender=gender
        )

    def _ensure_local_model(self):
        """Lazy load HuggingFace model and tokenizer (called on first generation)"""
        if self._hf_model is not None:
            return

        logger.info(f"Loading HuggingFace model: {self.model_name}")

        torch = _import_torch()
        AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, pipeline, _, _ = _import_transformers()

        # Load tokenizer
        tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token or "<|endoftext|>"

        # Configure model loading
        model_kwargs = {}

        # Add quantization config if enabled and GPU available
        if self.use_quantization and torch.cuda.is_available():
            logger.info("Loading with 4-bit quantization (GPU)")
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

        # Load base model
        model = AutoModelForCausalLM.from_pretrained(self.model_name, **model_kwargs)

        # Load LoRA adapters if provided
        if self.adapter_path:
            try:
                _, _, _, PeftModel = _import_peft()
                logger.info(f"Loading LoRA adapters from: {self.adapter_path}")
                model = PeftModel.from_pretrained(model, self.adapter_path)
                logger.info("LoRA adapters loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load LoRA adapters: {e}")

        # Determine device for pipeline
        device = None if "device_map" in model_kwargs else (0 if torch.cuda.is_available() else -1)

        # Store components
        self._hf_model = model
        self._hf_tokenizer = tokenizer
        self._hf_pipeline = pipeline(
            "text-generation",
            model=model,
            tokenizer=tokenizer,
            device=device
        )

        logger.info(f"Model loaded successfully on device: {device if device is not None else 'auto'}")

    def _ensure_openai_client(self):
        """Lazy load OpenAI client (called on first generation)"""
        if self._openai is not None:
            return

        OpenAI = _import_langchain()
        api_key = os.environ.get("OPENAI_API_KEY")

        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment for openai backend")

        self._openai = OpenAI(temperature=0.9, max_tokens=30)
        logger.info("OpenAI client initialized")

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
        Generate creative names by blending two input names.

        Args:
            name1: First parent name
            name2: Second parent name
            gender: Gender context (female/male/neutral)
            temperature: Sampling temperature (higher = more creative)
            max_new_tokens: Maximum tokens to generate
            num_return_sequences: Number of names to generate

        Returns:
            List of generated name strings
        """
        prompt = self._make_prompt(name1, name2, gender)

        if self.backend == "local":
            self._ensure_local_model()

            # Generate using HuggingFace pipeline
            outputs = self._hf_pipeline(
                prompt,
                do_sample=True,
                temperature=temperature,
                max_new_tokens=max_new_tokens,
                num_return_sequences=num_return_sequences,
                pad_token_id=self._hf_tokenizer.pad_token_id,
                eos_token_id=self._hf_tokenizer.eos_token_id,
            )

            # Post-process outputs
            generated_names = [
                self._postprocess_output(item["generated_text"], prompt)
                for item in outputs
            ]

        elif self.backend == "openai":
            self._ensure_openai_client()

            # Generate using OpenAI
            generated_names = []
            for _ in range(num_return_sequences):
                output = self._openai(prompt)
                generated_names.append(self._postprocess_output(output, prompt))
        else:
            raise ValueError(f"Invalid backend: {self.backend}. Must be 'local' or 'openai'")

        # Store in Pinecone if enabled
        if self._pinecone_index:
            self._store_in_pinecone(generated_names, name1, name2, gender)

        return generated_names

    def _store_in_pinecone(self, names: List[str], name1: str, name2: str, gender: str):
        """
        Store generated names in Pinecone vector database.

        TODO: Replace placeholder embeddings with proper embedding model
        (e.g., sentence-transformers or OpenAI embeddings)
        """
        if not self._pinecone_index:
            return

        for i, name in enumerate(names):
            try:
                # PLACEHOLDER: Simple character-based embedding (not production-ready)
                # TODO: Use proper embeddings (sentence-transformers, OpenAI, etc.)
                vector = [float(ord(c) % 256) for c in (name[:128]).ljust(128, ' ')]

                metadata = {
                    "name": name,
                    "name1": name1,
                    "name2": name2,
                    "gender": gender
                }

                vector_id = f"{name1}-{name2}-{i}"
                self._pinecone_index.upsert([(vector_id, vector, metadata)])

            except Exception as e:
                logger.debug(f"Pinecone upsert failed for {name}: {e}")

    @staticmethod
    def _postprocess_output(generated_text: str, prompt: str) -> str:
        """
        Clean up generated text to extract just the name.

        Args:
            generated_text: Full generated text from model
            prompt: Original prompt to remove

        Returns:
            Cleaned name string
        """
        try:
            # Remove prompt prefix
            text = generated_text[len(prompt):].strip()
        except Exception:
            text = generated_text.strip()

        # Extract first line only
        first_line = text.splitlines()[0].strip()

        # Remove common surrounding punctuation
        cleaned = first_line.strip(' \n"\'.,;:()[]{}')

        return cleaned


# ============================================================================
# Training Utilities (LoRA Fine-tuning)
# ============================================================================

def load_baby_names_dataset(split: str = "train"):
    """
    Load baby names dataset from HuggingFace Hub.

    Args:
        split: Dataset split ('train' or 'test')

    Returns:
        List of baby names
    """
    load_dataset = _import_datasets()
    dataset = load_dataset('jbrazzy/baby_names', split=split)
    return dataset['name']


def prepare_dataset_for_training(names: List[str], tokenizer, max_length: int = 128):
    """
    Prepare baby names for causal LM fine-tuning.

    Args:
        names: List of baby names
        tokenizer: HuggingFace tokenizer
        max_length: Maximum sequence length

    Returns:
        Tokenized encodings with labels
    """
    def format_name_prompt(name):
        return f"Generate a creative baby name:\n{name}"

    # Tokenize all names
    encodings = tokenizer(
        [format_name_prompt(name) for name in names],
        truncation=True,
        padding="max_length",
        max_length=max_length,
        return_tensors="pt"
    )

    # For causal LM, labels are same as input_ids
    encodings["labels"] = encodings["input_ids"].clone()

    return encodings


def train_with_lora(
    model_name: str = DEFAULT_MODEL_NAME,
    output_dir: str = "./lora_adapters",
    num_epochs: int = 3,
    batch_size: int = 4,
    learning_rate: float = 2e-4,
    use_mlflow: bool = True,
):
    """
    Fine-tune model using LoRA (Parameter Efficient Fine-Tuning).

    LoRA benefits:
    - Trains <1% of parameters (much faster)
    - Uses 3x less memory
    - Saves only ~50MB instead of 3GB
    - Easy to swap adapters for different use cases

    Args:
        model_name: Base HuggingFace model to fine-tune
        output_dir: Directory to save LoRA adapters
        num_epochs: Number of training epochs
        batch_size: Training batch size
        learning_rate: Learning rate
        use_mlflow: Enable MLflow experiment tracking

    Returns:
        Tuple of (model, tokenizer)
    """
    logger.info("Starting LoRA fine-tuning...")

    # Import dependencies
    torch = _import_torch()
    AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, _, TrainingArguments, Trainer = _import_transformers()
    LoraConfig, get_peft_model, prepare_model_for_kbit_training, _ = _import_peft()

    # Load base model with quantization
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    quantization_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type="nf4"
    )

    base_model = AutoModelForCausalLM.from_pretrained(
        model_name,
        quantization_config=quantization_config,
        device_map="auto"
    )

    # Prepare for training
    base_model = prepare_model_for_kbit_training(base_model)

    # Configure LoRA
    lora_config = LoraConfig(
        r=16,  # LoRA rank
        lora_alpha=32,
        target_modules=["q_proj", "v_proj"],  # Attention layers
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM"
    )

    # Add LoRA adapters
    model = get_peft_model(base_model, lora_config)
    model.print_trainable_parameters()  # Show how few params we're training

    # Load dataset
    train_names = load_baby_names_dataset(split="train")
    train_encodings = prepare_dataset_for_training(train_names, tokenizer)

    # Training arguments
    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=num_epochs,
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=4,
        learning_rate=learning_rate,
        logging_steps=10,
        save_strategy="epoch",
        fp16=torch.cuda.is_available(),
        report_to="mlflow" if use_mlflow else "none",
    )

    # Create trainer
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_encodings,
    )

    # Train
    logger.info("Training started...")
    trainer.train()

    # Save LoRA adapters only
    model.save_pretrained(output_dir)
    logger.info(f"LoRA adapters saved to {output_dir} (~50MB)")

    return model, tokenizer


# ============================================================================
# API Helper Functions
# ============================================================================

def create_generator_for_api(
    backend: str = "local",
    model_name: str = DEFAULT_MODEL_NAME,
    adapter_path: Optional[str] = None,
    use_quantization: bool = True,
) -> NameGenerator:
    """
    Factory function to create a NameGenerator optimized for API usage.

    Examples:
        # Pre-trained model (default)
        generator = create_generator_for_api()

        # Fine-tuned model with LoRA adapters
        generator = create_generator_for_api(adapter_path="./lora_adapters")

        # OpenAI fallback
        generator = create_generator_for_api(backend="openai")

    Args:
        backend: 'local' or 'openai'
        model_name: HuggingFace model name
        adapter_path: Path to LoRA adapters (optional)
        use_quantization: Use 4-bit quantization

    Returns:
        Configured NameGenerator instance
    """
    return NameGenerator(
        backend=backend,
        model_name=model_name,
        adapter_path=adapter_path,
        use_quantization=use_quantization,
    )


# ============================================================================
# Example Usage
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("HuggingFace Name Generator - Example Usage")
    print("=" * 70)

    # Example 1: Basic local generation
    print("\n[Example 1] Local generation with Qwen model (quantized)")
    print("-" * 70)
    generator = create_generator_for_api(backend="local", use_quantization=True)
    names = generator.generate("Emma", "Liam", "female", num_return_sequences=3)
    print(f"Generated names: {names}")

    # Example 2: OpenAI fallback
    print("\n[Example 2] OpenAI backend (requires OPENAI_API_KEY)")
    print("-" * 70)
    print("# Uncomment to test:")
    print("# generator = create_generator_for_api(backend='openai')")
    print("# names = generator.generate('Emma', 'Liam', 'female')")

    # Example 3: Fine-tuned model with LoRA
    print("\n[Example 3] Load fine-tuned model with LoRA adapters")
    print("-" * 70)
    print("# After training with train_with_lora():")
    print("# generator = create_generator_for_api(adapter_path='./lora_adapters')")
    print("# names = generator.generate('Emma', 'Liam', 'female')")

    # Example 4: Training
    print("\n[Example 4] Train with LoRA fine-tuning")
    print("-" * 70)
    print("# Uncomment to train:")
    print("# model, tokenizer = train_with_lora()")
    print("# This saves ~50MB adapter weights to ./lora_adapters/")

    print("\n" + "=" * 70)
    print("Ready for API integration!")
    print("=" * 70)
