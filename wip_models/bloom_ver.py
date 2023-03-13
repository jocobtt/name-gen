import streamlit as st 
from transformers import pipeline, AutoTokenizer, AutoModelWithLMHead
import torch
import os
import datasets
import requests

def convert(gender):
    model = pipeline('text-generation', model='bigscience/bloom-1b1')
#    how can I further customize this name?
    tokenizer = AutoTokenizer.from_pretrained("bigscience/bloom-1b1")
#   model = AutoModelWithLMHead.from_pretrained("bloomberg/bloomberg-lm-head")
    prompt = f"Generate a name for a {gender} child"
    input_ids = torch.tensor(tokenizer.encode(prompt, return_tensors='pt')).unsqueeze(0)

    # Generate the names
    with torch.no_grad():
        outputs = model.generate(input_ids)

    generated_names = tokenizer.decode(outputs[0], skip_special_tokens=True)

    print(generated_names)
    return generated_names[0]
#    result = model(text, repetition_penalty = 2.0, max_length=200, num_beams = 2, num_beam_groups = 2, top_k=1, temperature=0.9, diversity_penalty = 0.9)
#    result = model(text, repetition_penalty = 2.0, max_length=200, num_beams = 2, num_beam_groups = 2, top_k=1, temperature=0.9, diversity_penalty = 0.9)
#    return result[0]['generated_text']


st.title("Bloom: Input the following fields to generate a name")
text = st.text_input("Enter gender of baby:")
real_text = "generate a name for a baby" + text  
if st.button("Generate a name"):
    result = convert(text)
    st.success(result)

def use_bloom(problem, template, prompt, model= "bigscience/bloom-1b1"):
    API_URL=f"https://api-inference.huggingface.co/models/{model}"
    HF_TOKEN=os.environ["HF_TOKEN"]
    headers = {"Authorization:" f"Bearer {HF_TOKEN}"}
    if len(problem) == 0 and len(template) == 0:
        p = prompt
    else: 
        p = problem + "A: " + template 
    
    print(f"Final prompt: {p}")
    data = {"inputs": p, "parameters": 
            {"max_new_tokens": 100, "temperature": 0.9, "top_k": 50, 
            "top_p": 0.95, "repetition_penalty": 1.0, "do_sample": True, "num_return_sequences": 1},
            "options": {"wait_for_model": True, "use_cache": True},
            }
    response = requests.post(API_URL, headers=headers, json=data)
    output = response.json()
    output_tmp = output[0]["generated_text"]
    solution = output_tmp.split("\nQ: ")[0]
    return solution

if __name__ == "__main__":
    problem = "Generate a name for a baby"
    template = ""
    prompt = "Generate a name for a baby"
    print(use_bloom(problem, template, prompt))

def gen_2(gender):
    from transformers import pipeline, AutoTokenizer, BloomModel, GenerationConfig
    from datasets import load_dataset
    import torch 
    tokenizer = AutoTokenizer.from_pretrained("bigscience/bloom-1b1")
    model = BloomModel.from_pretrained("bigscience/bloom-1b1")

    prompt = f"Generate a list of names for a baby {gender}"
    input_ids = tokenizer(prompt, return_tensors='pt').input_ids

    outputs = model.generate(input_ids, max_length=100, do_sample=True, top_k=50, top_p=0.95, temperature=0.9, num_return_sequences=1, max_new_tokens = 100)
    generated_names = tokenizer.decode(outputs[0], skip_special_tokens=True)
    return generated_names

# https://huggingface.co/spaces/sandeepmajumdar/Bloom-Slim-Text-Generation/tree/main
# https://wandb.ai/yuvraj/uncategorized/reports/Building-Four-ML-Powered-Language-Applications-with-Bloom--VmlldzoyNDAyMTg1
# https://huggingface.co/czearing/article-title-generator/tree/main
# https://huggingface.co/docs/transformers/v4.18.0/en/main_classes/text_generation
# https://huggingface.co/docs/transformers/generation_strategies