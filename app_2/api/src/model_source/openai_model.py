def generate(data: TextRequest):
    openai.api_key = os.environ.get("VITE_OPENAI_API_KEY")
    prompt = f'''Generate a baby name for a {data.gender} baby. Return a unique name, do not repeat. Limit the meaning to one sentence. Return the name in the following json format:
    {{
    name: "",
    meaning: "",
    origin: "",
    uniqueness: 0.0,
    }}'''
    headers = {"Content-Type": "application/json",
               "Authorization": "Bearer " + os.environ.get("VITE_OPENAI_API_KEY")}
    requestOptions = {
        "messages": [{"role": "system", "content": prompt},],
        "model": "gpt-3.5-turbo",
        "temperature": 0.5,
        "max_tokens": 100,
    }
    try:
        response = requests.post("https://api.openai.com/v1/chat/completions", json = requestOptions, headers = headers)
        print("Raw response from OpenAI API:", response.json())
        #  return as json object 
        answer = response.json()["choices"][0]["message"]["content"]
        print(answer)
        parsedOutput = json.loads(answer)
        print(parsedOutput)
        return parsedOutput