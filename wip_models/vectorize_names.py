# create a script to create a vector database of the names
from pinecone import Pinecone, PodSpec
import tiktoken
from tqdm import tqdm
import pandas as pd
import openai
from openai import OpenAI
from datasets import load_dataset
import os
import numpy as np
from dotenv import load_dotenv

# have columns of name, sex, year, count
def load_n_embed(dataset, vector_db, model):
    # load the dataset from huggingface 
    data = load_dataset(dataset, split = 'train', download_mode='force_redownload')
    #test_data = load_dataset(dataset, split = 'test', download_mode='force_redownload')
    # want to add "test" or "train" as a column to the dataset
    data = data.to_pandas()

    
    # load our api's 
    load_dotenv()
    # pinecone stuff 
    openai.api_key = os.getenv("OPENAI_API_KEY")

    MODEL = model
    PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
    pc = Pinecone(api_key = PINECONE_API_KEY)

    # connect to our index
    index = pc.Index(vector_db)

    batch_size = 32
    for i in tqdm(range(0, len(data['Names']), batch_size)):
        print('index: ', i)

        # end position of batch
        i_end = min(i + batch_size, len(data['Names']))

        # get the batch from the dataframe
        lines = data['Names'][i:i_end].tolist()

        years = data['Year'][i:i_end]
        sexs = data['Sex'][i:i_end]
        counts = data['Count'][i:i_end]

        # get metadata 
        metadatas = []
        for line, year, sex, count in zip(
            lines, years, sexs, counts
        ):
            metadatas.append({
                "year": year,
                "sex": sex,
                "count": count
            })

        ids = [str(n) for n in range(i, i_end)]

        # create our embeddings
        client = OpenAI()
        def embed(text, mod_name=MODEL):
            res = client.embeddings.create(input=text, model=mod_name)
            doc_embeds = [r.embedding for r in res.data]
            return doc_embeds

        embeds = embed(lines, MODEL)
        # prep metadata and upsert batch
        to_upsert = zip(ids, embeds, metadatas)

        for idx, embed in enumerate(embeds):
            if np.isnan(embed).any():
                print("found nan values in embedding for index: {idx}")
                # can either fill or filter out nans 
                # filter out - 
                del embeds[idx]
                # fill nan
                # embeds[idx] = np.nan_to_num(embed)
        # upsert to index
        index.upsert(vectors = list(to_upsert), namespace = "baby_names")

    return index

if __name__ == "__main__":
    load_dotenv()
    index = load_n_embed("jbrazzy/baby_names", 'bb-name', "text-embedding-3-small")

