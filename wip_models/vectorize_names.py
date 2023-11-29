# create a script to create a vector database of the names
import pinecone 
import tiktoken
from tqdm import tqdm
import pandas as pd
import openai
from datasets import load_dataset
import os
import numpy as np
from dotenv import load_dotenv

# have columns of name, sex, year, count
def load_n_embed(dataset, vector_db, model):
    # load the dataset from huggingface 
    data = load_dataset(dataset, split = 'train')
    test_data = load_dataset(dataset, split = 'test')
    # combine the two whole datasets into one
    data = data.append(test_data)

    # create a dataframe from the dataset
    data = pd.DataFrame(data)
    # create a list of names from the dataframe
    
    # pinecone stuff 
    openai.api_key = os.getenv("OPENAI_API_KEY")

    MODEL = model

    pinecone.init(api_key = os.getenv("PINECONE_API_KEY"), environment = 'gcp-starter')

    if "baby-name" not in pinecone.list_indexes():
        #
        pinecone.create_index(name="baby-name", metric="cosine", dimension=1536)

    # connect to our index
    index = pinecone.Index("baby-name")

    batch_size = 32
    for i in tqdm(range(0, len(data['names']), batch_size)):
        print('index: ', i)

        # end position of batch
        i_end = min(i + batch_size, len(data['names']))

        # get the batch from the dataframe
        lines = data['names'][i:i_end].tolist()

        years = data['year'][i:i_end]
        sexs = data['sex'][i:i_end]
        counts = data['count'][i:i_end]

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
        res = openai.Embedding.create(input=lines, engine=MODEL)
        embeds = [record['embedding'] for record in res['data']]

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
        index.upsert(vectors = list(to_upsert))

    return index



