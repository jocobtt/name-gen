import streamlit as st 
#from transformers import pipeline, AutoTokenizer, AutoModelWithLMHead
import torch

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

def app():
    st.title("Bloom: Input the following fields to generate a name")
    #text = st.text_input("Enter gender, parent_name, parent_name2, and birth_date")
    #if st.button("Generate a name"):
        #result = convert(text)
        #st.success(result)

# https://huggingface.co/spaces/sandeepmajumdar/Bloom-Slim-Text-Generation/tree/main
