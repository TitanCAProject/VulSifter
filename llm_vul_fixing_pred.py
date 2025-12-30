import json
import os
import argparse
import numpy as np
import torch
import random
from transformers import AutoModelForCausalLM, AutoTokenizer
from langchain.prompts import PromptTemplate
from langchain_core.runnables import RunnableSequence
from langchain_community.llms import HuggingFacePipeline
from transformers import pipeline
from tqdm import tqdm
from typing import List, Dict
from huggingface_hub import login


def set_seed(s):
    random.seed(s)
    np.random.seed(s)
    torch.manual_seed(s)
    torch.cuda.manual_seed_all(s)
    os.environ['PYTHONHASHSEED'] = str(s)


# Single template definition
TEMPLATE = PromptTemplate(
    input_variables=["original", "revised", "commit"],
    template="""
As a cybersecurity expert, analyze the provided "Original" and "Revised" code snippets from a commit along with the commit message, where the "Original" code represents the state prior to the changes, and the "Revised" code represents the state after the changes. **Evaluate the changes made in terms of vulnerability fixing on a scale of 0-4**. The length of the code snippet should not influence your assessment; focus on evaluating the logic line by line.

- A score of 0 indicates that the changes made from the "Original" code to the "Revised" code **are not related to fixing vulnerabilities**.
- A score of 4 indicates that the changes made from the "Original" code to the "Revised" code **are clearly focused on fixing vulnerabilities**.

Commit Message:
{commit}

Original code snippet (code before changes):
```
{original}
```

Revised code snippet (code after changes):
```
{revised}
```

Please **just output a number from 0 to 4** to indicate the extent of vulnerability fixing: '0' means no vulnerability fixing at all, while '4' signifies comprehensive vulnerability fixing.
"""
)


def get_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--token", type=str, default=None)
    parser.add_argument(
        "--models",
        nargs='+',
        default=["meta-llama/Llama-3.1-8B-Instruct"],
        help="List of model names to run sequentially"
    )
    return parser.parse_args()


def initialize_llm(model_name: str):
    print(f"Initializing {model_name}...")
    tokenizer = AutoTokenizer.from_pretrained(
        model_name,
        trust_remote_code=True,
    )

    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
        device_map="auto",
        trust_remote_code=True,
    )

    pipe = pipeline(
        "text-generation",
        model=model,
        tokenizer=tokenizer,
        max_new_tokens=20,
        do_sample=False,
        num_beams=1,
        top_k=None,  # Disable top-k sampling
        top_p=None,  # Disable top-p sampling
        temperature=None,  # Set default temperature
        pad_token_id=tokenizer.eos_token_id,
        eos_token_id=tokenizer.eos_token_id,
        return_full_text=False,
        repetition_penalty=1.0,
    )

    llm = HuggingFacePipeline(pipeline=pipe)

    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    return llm


def get_test_data() -> List[Dict]:
    """Return embedded test data for testing"""
    test_data = [
        {
            "commit_id": "https://github.com/trinodb/trino/commit/1d49e8e2ed1183531c6a7fac7b4eb36f05c145ed#diff-c97e3bbca82a66977fec2ad333e149a49f1a10f35bbee472693cf6f6af7a3a42",
            "file_name": "core/trino-main/src/main/java/io/trino/operator/scalar/SequenceFunction.java",
            "function_name": "sequenceDateYearToMonth",
            "commit_message": "Fix long overflow for scalar function 'sequence'",
            "original_function": [
                "public static Block sequenceDateYearToMonth(\n            @SqlType(StandardTypes.DATE) long start,\n            @SqlType(StandardTypes.DATE) long stop,\n            @SqlType(StandardTypes.INTERVAL_YEAR_TO_MONTH) long step)\n    {\n        checkValidStep(start, stop, step);\n\n        int length = toIntExact(diffDate(MONTH, start, stop) / step + 1);\n        checkMaxEntry(length);\n\n        BlockBuilder blockBuilder = DATE.createBlockBuilder(null, length);\n\n        int value = 0;\n        for (int i = 0; i < length; ++i) {\n            DATE.writeLong(blockBuilder, DateTimeOperators.datePlusIntervalYearToMonth(start, value));\n            value += step;\n        }\n\n        return blockBuilder.build();\n    }"],
            "new_function": [
                "public static Block sequenceDateYearToMonth(\n            @SqlType(StandardTypes.DATE) long start,\n            @SqlType(StandardTypes.DATE) long stop,\n            @SqlType(StandardTypes.INTERVAL_YEAR_TO_MONTH) long step)\n    {\n        checkValidStep(start, stop, step);\n\n        int length = checkMaxEntry(diffDate(MONTH, start, stop) / step + 1);\n\n        BlockBuilder blockBuilder = DATE.createBlockBuilder(null, length);\n\n        int value = 0;\n        for (int i = 0; i < length; ++i) {\n            DATE.writeLong(blockBuilder, DateTimeOperators.datePlusIntervalYearToMonth(start, value));\n            value += step;\n        }\n\n        return blockBuilder.build();\n    }"]
        },
        {
            "commit_id": "https://github.com/AlphaWallet/alpha-wallet-android/commit/e184757cac9bcd2833c9dd3b8717eb43237b9566",
            "file_name": "app/src/main/java/com/alphawallet/app/entity/walletconnect/NamespaceParser.java",
            "function_name": "parseProposal",
            "commit_message": "Fix crash (#3241)\n\n* Fix NPE\n\n* Fix IllegalStateException\n\n* Fix NPE",
            "original_function": [
                "public void parseProposal(Map<String, Wallet.Model.Namespace.Proposal> requiredNamespaces)\n    {\n        for (Map.Entry<String, Wallet.Model.Namespace.Proposal> entry : requiredNamespaces.entrySet())\n        {\n            chains.addAll(entry.getValue().getChains());\n            methods.addAll(entry.getValue().getMethods());\n            events.addAll(entry.getValue().getEvents());\n        }\n    }"],
            "new_function": [
                "public void parseProposal(Map<String, Wallet.Model.Namespace.Proposal> requiredNamespaces)\n    {\n        for (Map.Entry<String, Wallet.Model.Namespace.Proposal> entry : requiredNamespaces.entrySet())\n        {\n            List<String> chains = entry.getValue().getChains();\n            if (chains != null)\n            {\n                this.chains.addAll(chains);\n            }\n            methods.addAll(entry.getValue().getMethods());\n            events.addAll(entry.getValue().getEvents());\n        }\n    }"]
        },
        {
            "commit_id": "https://github.com/DSpace/DSpace/commit/84ac53c7c2839f901d73247d33de63e67e32258c",
            "file_name": "dspace-server-webapp/src/main/java/org/dspace/app/rest/repository/RequestItemRepository.java",
            "function_name": "createAndReturn",
            "commit_message": "Security issue fixed: request item token exposed",
            "original_function": [
                "public RequestItemRest createAndReturn(Context ctx)\n            throws AuthorizeException, SQLException {\n        // ... (truncated for brevity)\n        return requestItemConverter.convert(ri, Projection.DEFAULT);\n    }"],
            "new_function": [
                "public RequestItemRest createAndReturn(Context ctx)\n            throws AuthorizeException, SQLException {\n        // ... (truncated for brevity)\n        // #8636 - Security issue: Should not return RequestItemRest to avoid token exposure\n        return null;\n    }"]
        }
    ]

    print(f"Loaded {len(test_data)} test samples")
    return test_data


def process_data_with_model(
        model_name: str,
        llm,
        data: List[Dict],
        set_function: set
) -> None:
    """Process data with a specific model and print results"""
    print(f"\nProcessing with model: {model_name}")
    print("=" * 60)

    sequence = RunnableSequence(TEMPLATE, llm)

    for idx, row in enumerate(tqdm(data, desc=f"Processing with {model_name}")):
        try:
            original_function = row.get('original_function', [None])[0]
            revised_function = row.get('new_function', [None])[0]

            if original_function is None:
                continue

            identifier = row['commit_id'] + row['file_name'] + original_function + revised_function
            if identifier in set_function:
                continue
            set_function.add(identifier)

            result = sequence.invoke({
                "original": original_function,
                "revised": revised_function,
                "commit": row['commit_message']
            })

            filled_prompt = TEMPLATE.format(
                original=original_function,
                revised=revised_function,
                commit=row['commit_message']
            )

            response = result.replace(filled_prompt, "").strip()

            print(f"\nSample {idx + 1}:")
            print(f"File: {row['file_name']}")
            print(f"Function: {row['function_name']}")
            print(f"Commit: {row['commit_message']}")
            print(f"Vulnerability Score: {response}")
            print("-" * 40)

        except Exception as e:
            print(f"\nError processing sample {idx + 1}:")
            print(f"File: {row.get('file_name', 'N/A')}")
            print(f"Function: {row.get('function_name', 'N/A')}")
            print(f"Error: {str(e)}")
            print("-" * 40)

    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def main():
    args = get_args()
    set_seed(args.seed)

    if args.token:
        login(token=args.token)

    for model_name in args.models:
        llm = initialize_llm(model_name)

        try:
            set_function = set()
            data = get_test_data()

            process_data_with_model(
                model_name,
                llm,
                data,
                set_function
            )

        except Exception as e:
            print(f"Error processing model {model_name}: {e}")
            continue

        del llm
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
