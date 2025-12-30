export CUDA_VISIBLE_DEVICES=1

pip3 install torch --user
pip3 install tiktoken --user
pip3 install tabulate --user
pip3 install colorama --user
pip3 install scikit-learn --user
pip3 install transformers --user
pip3 install accelerate --user
pip3 install bitsandbytes --user
pip3 install datasets --user
pip3 install peft --user
pip3 install wandb --user
pip3 install trl --user
pip3 install numpy --user
pip3 install langchain --user
pip3 install -U langchain-community --user
pip3 install -U "huggingface_hub[cli]" --user

python3 llm_vul_fixing_pred.py --models /.../Qwen2.5-3B-cleanvul-1024/ \
