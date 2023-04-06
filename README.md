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
- Styling - make it look good 
- Reaction time and consistency of api responses 
- improve prompts for llms & hf 
- finish pytorch model 
- visualize model performance 
- include upvote button if you like the name & include way to create personal profiles? 
- get surprise page working