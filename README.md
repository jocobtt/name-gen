Idea here is to host a simple streamlit app that can generate baby names and host it on gcp cloud run


Eventually lets try using firebase and react or something to do this in order to learn app dev better

Plug this into mlflow as well since having some sort of mlops part would be helpful for learning/blogging.

In front end also include name origin references. 

https://github.com/k3ai

https://daleonai.com/building-a-deep-learning-powered-baby-name-generator

https://livecodestream.dev/post/lstm-based-name-generator-first-dive-into-nlp/

https://github.com/smirzaei/pytorch-generating-names-rnn

https://pytorch.org/tutorials/intermediate/char_rnn_generation_tutorial.html

https://www.kaggle.com/code/gokulkarthik/baby-name-generator-using-lstm-in-pytorch/notebook

https://www.pluralsight.com/tech-blog/nickname-generation-with-recurrent-neural-networks-with-pytorch/



See if we can't also try using bloom for this 


Should we move from cloud run to app engine? - at least use app engine or cloud run to host our fastapi api as well.
- https://www.nearform.com/blog/deploying-app-engine-google-cloud-platform/
- https://medium.com/analytics-vidhya/deploying-fastapi-application-in-google-app-engine-in-standard-environment-dc061d3277a
- https://github.com/kamalgill/cloud-starterkit-fastapi-appengine
App dev side of things:
https://testdriven.io/blog/developing-a-single-page-app-with-fastapi-and-vuejs/ **
https://vuejsexamples.com/machine-learning-project-that-predicts-whether-an-email-is-spam-or-not/ **
https://github.com/adam-kwiatkowski/spambase-ml/blob/master
https://github.com/Faez-B/openAI-integration

To do:
[ ] - Styling - make it look good 
[X] - Reaction time and consistency of api responses 
[X] - improve prompts for llms & hf 
[ ] - finish pytorch model 
[ ] - visualize model performance 
[ ] - include upvote button if you like the name & include way to create personal profiles? 
[X] - get surprise page working


Authentication: 
Enable Cloud Run Invoker Role:
You should give the Cloud Run Invoker role to an identity that represents your Vercel-based frontend. However, Vercel does not have a Google-managed identity. Therefore, you would typically need to create a service account in Google Cloud, download its JSON key, and use that to authenticate requests from Vercel to Cloud Run.

The challenge is securely using this service account key within your Vercel frontend without exposing it, which can be complex and not recommended due to security risks.

Service-to-Service Authentication:
If your Vercel frontend backend was also hosted on Google Cloud, you could use Google's service-to-service authentication mechanisms, which allow you to directly invoke a Cloud Run service. However, since Vercel is external to Google Cloud, this is not directly applicable.

Check Origin Header:
Cloud Run can be configured to check the Origin header in requests to ensure they come from your Vercel domain. This is not foolproof security (since HTTP headers can be spoofed) but can deter casual unauthorized access.

You could implement this by modifying your FastAPI application to check the Origin header:

python
Copy code
from fastapi import FastAPI, Request, HTTPException

app = FastAPI()

@app.middleware("http")
async def check_origin_header(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin != "https://your-vercel-domain.com":
        raise HTTPException(status_code=403, detail="Access forbidden")
    response = await call_next(request)
    return response
Use Cloud Endpoint Services:
Deploy a Google Cloud Endpoint in front of your Cloud Run service. Cloud Endpoints can validate JSON Web Tokens (JWTs), which you could issue from your Vercel frontend to authenticate requests.

Implement CORS:
Make sure to enable and configure Cross-Origin Resource Sharing (CORS) to accept requests from your Vercel domain only. This is more about client-side security and preventing unwanted browser requests.

Network Security:
Vercel doesn't provide a static range of IPs that you can whitelist to restrict traffic at the network level. Hence, relying on IP-based restrictions is not possible.

API Keys or JWTs:
Implement API key validation or JWTs within your Cloud Run service. The Vercel frontend would include this key or token in the request headers, and the FastAPI backend would validate it before serving the request.

Proxy Service:
Use a proxy service that can authenticate with Google Cloud Run, which your Vercel frontend would call instead of directly calling the Cloud Run service.



### To do:
- upsert and create vector database - just need to run the script/create one remotely
- improve ui for app 
- open source/self hosted model 
- improve model inputs - want to be able to add a few more elements into the model (ie name theme, randomness etc.)
- work on mlops/llmops aspect of things (will have to be done on my own model)
    + training/etl pipeline
- finalize model hosting (terraform code etc.)