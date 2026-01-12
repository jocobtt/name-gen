def generate_name():
    import markovify
    import pandas as pd
    from datasets import load_dataset
    import pickle
    # upload this dataset to cloud storage 
    data = load_dataset("jbrazzy/baby_names", split="train")

    df = data.to_pandas()


#    take out first column where second column is M 
    male_names = df[df["Sex"] == "M"]
    female_names = df[df["Sex"] == "F"]
    model = markovify.Text(female_names.Names.tolist(), state_size=2)
    # pickle the model
    with open('female_model.pkl', 'wb') as f:
        pickle.dump(model, f)
    model1 = markovify.Text(male_names.Names.tolist(), state_size=2)
        # pickle the model
    with open('male_model.pkl', 'wb') as f:
        pickle.dump(model1, f)


if __name__ == "__main__":
    generate_name()
