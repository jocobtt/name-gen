// https://vercel.com/guides/using-express-with-vercel
// https://jonathans199.medium.com/deploy-node-js-express-api-to-vercel-dbf4461795a5
// will probably want the backend handled by vercel/express
// https://syntackle.live/blog/how-to-create-and-deploy-an-express-js-app-to-vercel-ljgvGrsCH7ioHsAxuw3G/
//https://www.bacancytechnology.com/blog/chatgpt-integration-with-node-and-vue
// https://vercel.com/blog/gpt-3-app-next-js-vercel-edge-functions



// maybe try using langchain for this? 
const { Router } = require('express');
const router = Router();
const z = require('zod');
const { Configuration, OpenAIApi } = require('openai-api');
const { axios } = require('axios');
const { nuxt } = require('nuxt');

const questionSchema = z.object({
    text: z.string().min(2, "Please enter a question."),
    prevName: z.optional(z.array(z.string())),
});

function isJsonString(str) {
    try {
        JSON.parse(str);
    } catch (e) {
        return false;
    }
    return true;
}

router.post("/llm", async (req, res) => {
    let stage = 0;
    try {
        let body = req.body;
        stage = 1;
        if (isJsonString(body)) {
            body = JSON.parse(req.body);
        }

        const prev = body.prevName?.map((name) => name + " ").join("\n") ?? '';

        stage = 2;
        console.log(prev)
        const prompt = ```generate a name for a baby```;

        stage = 3;
        console.log("trying");

        const openAIRes = await axios.post(
            "https://api.openai.com/v1/chat/completions",
            {
                prompt: prompt,
                max_tokens: 100,
                temperature: 0.7,
                top_p: 1,
                frequency_penalty: 0,
                presence_penalty: 0.6,
            },
            {
                headers: {
                    Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
                    Accept: "application/json",
                },
            }
        );
        stage = 11;
        const answer = openAIRes.data.choices[0].message.content;

        res.status(200).json({ answer: answer });
        } catch (err) {
            console.log(err.message);
            res.status(400).json({
                error: err,
                message: err.message,
                stage: stage,
                body: req.body,
            });
        }
    });

module.exports = {
    path: "/llm",
    handler: router
}