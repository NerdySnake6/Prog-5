PYTHON = python
PROTOC = $(PYTHON) -m grpc_tools.protoc
MS = microservices

.PHONY: generate demo recommendations marketplace test

generate:
	$(PROTOC) -I protos --python_out=. --pyi_out=. protos/library/v1/library.proto \
		protos/encoding_demo.proto protos/evolution/v1/user.proto protos/evolution/v2/user.proto
	$(PROTOC) -I protos --python_out=. --pyi_out=. --grpc_python_out=. \
		protos/helloworld.proto protos/stats.proto protos/library/v1/library_service.proto
	$(PROTOC) -I $(MS)/protos --python_out=$(MS)/recommendations --pyi_out=$(MS)/recommendations \
		--grpc_python_out=$(MS)/recommendations $(MS)/protos/recommendations.proto
	$(PROTOC) -I $(MS)/protos --python_out=$(MS)/marketplace --pyi_out=$(MS)/marketplace \
		--grpc_python_out=$(MS)/marketplace $(MS)/protos/recommendations.proto

demo: generate
	$(PYTHON) protobuf_demo.py
	$(PYTHON) grpc_demo.py

recommendations:
	cd $(MS)/recommendations && $(PYTHON) recommendations.py

marketplace:
	cd $(MS)/marketplace && $(PYTHON) -m uvicorn marketplace:app --host 127.0.0.1 --port 8001

test:
	cd $(MS)/recommendations && $(PYTHON) -m pytest -q
	cd $(MS)/marketplace && $(PYTHON) -m pytest -q
